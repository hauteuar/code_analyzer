# app/services/report_generator.py
import logging
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from datetime import datetime
import os

from app.models.component import Component, Field, Dependency, Analysis

logger = logging.getLogger(__name__)

class ReportGenerator:
    """Generate various reports and exports."""
    
    def __init__(self, db: Session):
        self.db = db
        
    async def export_component_json(self, component_id: int, include_source: bool = False) -> Dict[str, Any]:
        """Export single component as JSON."""
        component = self.db.query(Component).filter(Component.id == component_id).first()
        if not component:
            raise ValueError(f"Component {component_id} not found")
        
        data = {
            "export_info": {
                "timestamp": datetime.utcnow().isoformat(),
                "type": "single_component",
                "component_id": component_id
            },
            "component": {
                "id": component.id,
                "name": component.name,
                "type": component.type,
                "filename": component.filename,
                "business_purpose": component.business_purpose,
                "status": component.status,
                "metrics": {
                    "field_count": component.field_count,
                    "line_count": component.line_count,
                    "file_size": component.file_size
                },
                "analysis_metadata": component.analysis_metadata
            },
            "fields": [
                {
                    "name": field.name,
                    "level": field.level,
                    "pic_clause": field.pic_clause,
                    "data_type": field.data_type,
                    "usage_pattern": field.usage_pattern,
                    "business_purpose": field.business_purpose,
                    "line_number": field.line_number,
                    "value_clause": field.value_clause,
                    "occurs_clause": field.occurs_clause
                }
                for field in component.fields
            ],
            "dependencies": {
                "outgoing": [
                    {
                        "type": dep.dependency_type,
                        "reference_name": dep.reference_name,
                        "is_missing": dep.is_missing,
                        "line_number": dep.line_number,
                        "context": dep.context,
                        "interface_type": dep.interface_type
                    }
                    for dep in component.dependencies_from
                ],
                "incoming": [
                    {
                        "type": dep.dependency_type,
                        "from_component": dep.from_component.name if dep.from_component else "Unknown",
                        "line_number": dep.line_number,
                        "context": dep.context
                    }
                    for dep in component.dependencies_to
                ]
            },
            "analyses": [
                {
                    "type": analysis.analysis_type,
                    "result": analysis.result,
                    "confidence": analysis.confidence_score,
                    "created_at": analysis.created_at.isoformat() if analysis.created_at else None
                }
                for analysis in component.analyses
            ]
        }
        
        if include_source and component.file_path:
            try:
                with open(component.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    data["source_code"] = f.read()
            except Exception as e:
                logger.warning(f"Could not read source file: {e}")
                data["source_code"] = f"Error reading source: {str(e)}"
        
        return data
    
    async def export_system_json(self, include_source: bool = False) -> Dict[str, Any]:
        """Export entire system as JSON."""
        components = self.db.query(Component).all()
        
        data = {
            "export_info": {
                "timestamp": datetime.utcnow().isoformat(),
                "type": "full_system",
                "total_components": len(components)
            },
            "summary": await self._generate_system_summary(components),
            "components": []
        }
        
        for component in components:
            comp_data = await self.export_component_json(component.id, include_source)
            data["components"].append(comp_data["component"])
            data["components"][-1]["fields"] = comp_data["fields"]
            data["components"][-1]["dependencies"] = comp_data["dependencies"]
            data["components"][-1]["analyses"] = comp_data["analyses"]
            
            if include_source and "source_code" in comp_data:
                data["components"][-1]["source_code"] = comp_data["source_code"]
        
        return data
    
    async def export_component_markdown(self, component_id: int, include_dependencies: bool = True, include_field_details: bool = True) -> str:
        """Export component as Markdown report."""
        component = self.db.query(Component).filter(Component.id == component_id).first()
        if not component:
            raise ValueError(f"Component {component_id} not found")
        
        md_lines = []
        
        # Header
        md_lines.extend([
            f"# Component Analysis Report: {component.name}",
            "",
            f"**Generated:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"**Component Type:** {component.type}",
            f"**Filename:** {component.filename}",
            f"**Status:** {component.status}",
            "",
            "## Overview",
            "",
            f"**Business Purpose:** {component.business_purpose or 'Not specified'}",
            "",
            "### Metrics",
            f"- **Lines of Code:** {component.line_count or 0:,}",
            f"- **Field Count:** {component.field_count or 0:,}",
            f"- **File Size:** {(component.file_size or 0) / 1024:.1f} KB",
            ""
        ])
        
        # Complexity Analysis
        if component.analysis_metadata and "complexity" in component.analysis_metadata:
            complexity = component.analysis_metadata["complexity"]
            md_lines.extend([
                "### Complexity Analysis",
                f"- **Cyclomatic Complexity:** {complexity.get('cyclomatic_complexity', 'N/A')}",
                f"- **Complexity Level:** {complexity.get('complexity_level', 'N/A')}",
                f"- **Statement Count:** {complexity.get('statement_count', 'N/A')}",
                f"- **Condition Count:** {complexity.get('condition_count', 'N/A')}",
                ""
            ])
        
        # Fields Section
        if include_field_details and component.fields:
            md_lines.extend([
                "## Fields Analysis",
                "",
                "| Field Name | Level | PIC Clause | Data Type | Usage Pattern | Business Purpose |",
                "|------------|-------|------------|-----------|---------------|------------------|"
            ])
            
            for field in component.fields[:20]:  # Limit to first 20 fields
                pic_clause = field.pic_clause or "N/A"
                data_type = field.data_type or "N/A"
                usage = field.usage_pattern or "N/A"
                purpose = (field.business_purpose or "N/A")[:50] + "..." if field.business_purpose and len(field.business_purpose) > 50 else (field.business_purpose or "N/A")
                
                md_lines.append(f"| {field.name} | {field.level or 'N/A'} | {pic_clause} | {data_type} | {usage} | {purpose} |")
            
            if len(component.fields) > 20:
                md_lines.append(f"| ... | ... | ... | ... | ... | *({len(component.fields) - 20} more fields)* |")
            
            md_lines.append("")
        
        # Dependencies Section
        if include_dependencies:
            outgoing_deps = component.dependencies_from
            incoming_deps = component.dependencies_to
            
            md_lines.extend([
                "## Dependencies Analysis",
                "",
                f"**Total Outgoing Dependencies:** {len(outgoing_deps)}",
                f"**Total Incoming Dependencies:** {len(incoming_deps)}",
                ""
            ])
            
            if outgoing_deps:
                md_lines.extend([
                    "### Outgoing Dependencies (Components this one uses)",
                    "",
                    "| Type | Reference | Status | Line | Context |",
                    "|------|-----------|--------|------|---------|"
                ])
                
                for dep in outgoing_deps[:10]:  # Limit to first 10
                    status = "❌ Missing" if dep.is_missing else "✅ Found"
                    context = (dep.context or "")[:30] + "..." if dep.context and len(dep.context) > 30 else (dep.context or "")
                    md_lines.append(f"| {dep.dependency_type} | {dep.reference_name} | {status} | {dep.line_number or 'N/A'} | {context} |")
                
                if len(outgoing_deps) > 10:
                    md_lines.append(f"| ... | ... | ... | ... | *({len(outgoing_deps) - 10} more dependencies)* |")
                
                md_lines.append("")
            
            if incoming_deps:
                md_lines.extend([
                    "### Incoming Dependencies (Components that use this one)",
                    "",
                    "| From Component | Type | Line | Context |",
                    "|----------------|------|------|---------|"
                ])
                
                for dep in incoming_deps[:10]:  # Limit to first 10
                    from_comp = dep.from_component.name if dep.from_component else "Unknown"
                    context = (dep.context or "")[:30] + "..." if dep.context and len(dep.context) > 30 else (dep.context or "")
                    md_lines.append(f"| {from_comp} | {dep.dependency_type} | {dep.line_number or 'N/A'} | {context} |")
                
                if len(incoming_deps) > 10:
                    md_lines.append(f"| ... | ... | ... | ... | *({len(incoming_deps) - 10} more dependencies)* |")
                
                md_lines.append("")
        
        # Recent Analyses
        recent_analyses = component.analyses[-3:] if component.analyses else []
        if recent_analyses:
            md_lines.extend([
                "## Recent Analysis Results",
                ""
            ])
            
            for analysis in recent_analyses:
                md_lines.extend([
                    f"### {analysis.analysis_type.replace('_', ' ').title()}",
                    f"**Confidence:** {analysis.confidence_score}%",
                    f"**Date:** {analysis.created_at.strftime('%Y-%m-%d %H:%M') if analysis.created_at else 'N/A'}",
                    ""
                ])
                
                if isinstance(analysis.result, dict):
                    for key, value in analysis.result.items():
                        if isinstance(value, list) and value:
                            md_lines.append(f"**{key.replace('_', ' ').title()}:**")
                            for item in value[:3]:  # Limit to first 3 items
                                md_lines.append(f"- {item}")
                            if len(value) > 3:
                                md_lines.append(f"- *({len(value) - 3} more items)*")
                        elif isinstance(value, str) and len(value) < 200:
                            md_lines.append(f"**{key.replace('_', ' ').title()}:** {value}")
                    md_lines.append("")
        
        return "\n".join(md_lines)
    
    async def export_system_markdown(self, include_dependencies: bool = True, include_field_details: bool = False) -> str:
        """Export system overview as Markdown."""
        components = self.db.query(Component).all()
        
        md_lines = []
        
        # Header
        md_lines.extend([
            "# System Analysis Report",
            "",
            f"**Generated:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"**Total Components:** {len(components)}",
            "",
            "## System Overview",
            ""
        ])
        
        # System Summary
        summary = await self._generate_system_summary(components)
        
        md_lines.extend([
            "### Metrics Summary",
            f"- **Total Components:** {summary['total_components']}",
            f"- **Total Fields:** {summary['total_fields']}",
            f"- **Total Dependencies:** {summary['total_dependencies']}",
            f"- **Total Lines of Code:** {summary['total_lines']:,}",
            f"- **Total File Size:** {summary['total_size_mb']:.1f} MB",
            f"- **Analysis Completion:** {summary['analysis_completion']:.1f}%",
            ""
        ])
        
        # Component Types
        if summary['component_types']:
            md_lines.extend([
                "### Component Types",
                ""
            ])
            for comp_type, count in summary['component_types'].items():
                md_lines.append(f"- **{comp_type.title()}:** {count} components")
            md_lines.append("")
        
        # Business Domains
        if summary['business_domains']:
            md_lines.extend([
                "### Business Domains",
                ""
            ])
            for domain, count in summary['business_domains'].items():
                md_lines.append(f"- **{domain.title()}:** {count} components")
            md_lines.append("")
        
        # Component Details
        md_lines.extend([
            "## Component Details",
            "",
            "| Component Name | Type | Status | Lines | Fields | Dependencies |",
            "|----------------|------|--------|-------|--------|--------------|"
        ])
        
        for component in components:
            deps_count = len(component.dependencies_from)
            md_lines.append(
                f"| {component.name} | {component.type} | {component.status} | "
                f"{component.line_count or 0:,} | {component.field_count or 0} | {deps_count} |"
            )
        
        md_lines.append("")
        
        # Issues Summary
        issues = await self._identify_system_issues(components)
        if issues:
            md_lines.extend([
                "## Issues and Recommendations",
                ""
            ])
            
            for category, issue_list in issues.items():
                if issue_list:
                    md_lines.extend([
                        f"### {category.replace('_', ' ').title()}",
                        ""
                    ])
                    for issue in issue_list:
                        md_lines.append(f"- {issue}")
                    md_lines.append("")
        
        return "\n".join(md_lines)
    
    async def generate_oracle_ddl(self, component: Component, table_prefix: str = "") -> str:
        """Generate Oracle DDL for component fields."""
        ddl_lines = []
        
        table_name = f"{table_prefix}{component.name.replace('-', '_').upper()}"
        
        ddl_lines.extend([
            f"-- Oracle DDL for component: {component.name}",
            f"-- Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"-- Source file: {component.filename}",
            "",
            f"CREATE TABLE {table_name} ("
        ])
        
        fields = component.fields
        for i, field in enumerate(fields):
            oracle_type = self._convert_pic_to_oracle(field.pic_clause)
            field_name = field.name.replace('-', '_').upper()
            
            # Add comments for business purpose
            comment = f" -- {field.business_purpose}" if field.business_purpose else ""
            comma = "," if i < len(fields) - 1 else ""
            
            ddl_lines.append(f"    {field_name:<30} {oracle_type}{comma}{comment}")
        
        ddl_lines.extend([
            ");",
            "",
            f"-- Add table comment",
            f"COMMENT ON TABLE {table_name} IS '{component.business_purpose or f'Table for {component.name}'}';",
            ""
        ])
        
        # Add column comments
        for field in fields:
            if field.business_purpose:
                field_name = field.name.replace('-', '_').upper()
                ddl_lines.append(
                    f"COMMENT ON COLUMN {table_name}.{field_name} IS '{field.business_purpose}';"
                )
        
        return "\n".join(ddl_lines)
    
    def _convert_pic_to_oracle(self, pic_clause: Optional[str]) -> str:
        """Convert COBOL PIC clause to Oracle data type."""
        if not pic_clause:
            return "VARCHAR2(100)"
        
        pic_upper = pic_clause.upper()
        
        # Numeric types with decimal
        if '9' in pic_upper and 'V' in pic_upper:
            parts = pic_upper.split('V')
            before_decimal = parts[0].count('9')
            after_decimal = parts[1].count('9') if len(parts) > 1 else 0
            
            # Handle parentheses notation
            if '(' in pic_upper:
                try:
                    # More complex parsing needed for mixed formats
                    total_digits = before_decimal + after_decimal
                    return f"NUMBER({total_digits},{after_decimal})"
                except:
                    pass
            
            total_digits = before_decimal + after_decimal
            return f"NUMBER({total_digits},{after_decimal})"
        
        # Integer numeric types
        elif '9' in pic_upper:
            length = pic_upper.count('9')
            if '(' in pic_upper:
                try:
                    num_str = pic_upper.split('(')[1].split(')')[0]
                    length = int(num_str)
                except:
                    pass
            return f"NUMBER({length})"
        
        # Character types
        elif 'X' in pic_upper:
            length = pic_upper.count('X')
            if '(' in pic_upper:
                try:
                    num_str = pic_upper.split('(')[1].split(')')[0]
                    length = int(num_str)
                except:
                    pass
            return f"VARCHAR2({min(length, 4000)})"  # Oracle VARCHAR2 limit
        
        # Alphabetic types
        elif 'A' in pic_upper:
            length = pic_upper.count('A')
            if '(' in pic_upper:
                try:
                    num_str = pic_upper.split('(')[1].split(')')[0]
                    length = int(num_str)
                except:
                    pass
            return f"VARCHAR2({min(length, 4000)})"
        
        # Default fallback
        return "VARCHAR2(100)"
    
    async def _generate_system_summary(self, components: List[Component]) -> Dict[str, Any]:
        """Generate system summary statistics."""
        summary = {
            "total_components": len(components),
            "total_fields": 0,
            "total_dependencies": 0,
            "total_lines": 0,
            "total_size_mb": 0,
            "component_types": {},
            "business_domains": {},
            "status_breakdown": {},
            "analysis_completion": 0
        }
        
        for component in components:
            # Accumulate totals
            summary["total_fields"] += component.field_count or 0
            summary["total_lines"] += component.line_count or 0
            summary["total_size_mb"] += (component.file_size or 0) / 1024 / 1024
            summary["total_dependencies"] += len(component.dependencies_from)
            
            # Component types
            comp_type = component.type
            summary["component_types"][comp_type] = summary["component_types"].get(comp_type, 0) + 1
            
            # Status breakdown
            status = component.status
            summary["status_breakdown"][status] = summary["status_breakdown"].get(status, 0) + 1
            
            # Business domains (simplified)
            domain = self._extract_domain_from_purpose(component.business_purpose)
            summary["business_domains"][domain] = summary["business_domains"].get(domain, 0) + 1
        
        # Calculate analysis completion
        analyzed_count = summary["status_breakdown"].get("analyzed", 0)
        summary["analysis_completion"] = (analyzed_count / summary["total_components"] * 100) if summary["total_components"] > 0 else 0
        
        return summary
    
    def _extract_domain_from_purpose(self, purpose: Optional[str]) -> str:
        """Extract business domain from component purpose."""
        if not purpose:
            return "general"
        
        purpose_lower = purpose.lower()
        
        domain_keywords = {
            "customer": ["customer", "client", "account"],
            "financial": ["financial", "accounting", "payment", "billing"],
            "inventory": ["inventory", "product", "item", "stock"],
            "order": ["order", "purchase", "sale", "transaction"],
            "reporting": ["report", "summary", "analysis"],
            "utility": ["utility", "common", "helper", "tool"]
        }
        
        for domain, keywords in domain_keywords.items():
            if any(keyword in purpose_lower for keyword in keywords):
                return domain
        
        return "general"
    
    async def _identify_system_issues(self, components: List[Component]) -> Dict[str, List[str]]:
        """Identify system-wide issues and recommendations."""
        issues = {
            "missing_dependencies": [],
            "complexity_issues": [],
            "maintenance_issues": [],
            "recommendations": []
        }
        
        # Check for missing dependencies
        total_missing = self.db.query(Dependency).filter(Dependency.is_missing == True).count()
        if total_missing > 0:
            issues["missing_dependencies"].append(f"Found {total_missing} missing dependencies across the system")
        
        # Check for high complexity components
        high_complexity_count = 0
        for component in components:
            if component.analysis_metadata and "complexity" in component.analysis_metadata:
                complexity_level = component.analysis_metadata["complexity"].get("complexity_level")
                if complexity_level in ["HIGH", "VERY_HIGH"]:
                    high_complexity_count += 1
        
        if high_complexity_count > 0:
            issues["complexity_issues"].append(f"{high_complexity_count} components have high complexity")
        
        # Check for maintenance issues
        unanalyzed_count = len([c for c in components if c.status != "analyzed"])
        if unanalyzed_count > 0:
            issues["maintenance_issues"].append(f"{unanalyzed_count} components are not fully analyzed")
        
        # Generate recommendations
        if total_missing > 0:
            issues["recommendations"].append("Resolve missing dependencies before modernization")
        
        if high_complexity_count > len(components) * 0.3:
            issues["recommendations"].append("Consider refactoring high-complexity components")
        
        if len(components) > 50:
            issues["recommendations"].append("Large system - consider modular modernization approach")
        
        return issues
