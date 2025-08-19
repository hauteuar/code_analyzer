# app/api/export.py
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from typing import Optional
import json
import csv
import io
from datetime import datetime

from app.database.connection import get_db
from app.models.component import Component, Field, Dependency
from app.services.report_generator import ReportGenerator

router = APIRouter()

@router.get("/json")
async def export_json(
    component_id: Optional[int] = None,
    include_source: bool = False,
    db: Session = Depends(get_db)
):
    """Export analysis results as JSON."""
    try:
        generator = ReportGenerator(db)
        
        if component_id:
            data = await generator.export_component# app/services/field_analyzer.py
import logging
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.models.component import Component, Field, Dependency
from app.utils.code_patterns import CobolPatterns

logger = logging.getLogger(__name__)

class FieldAnalyzer:
    """Analyze field usage patterns with MCP integration."""
    
    def __init__(self, db: Session):
        self.db = db
        self.patterns = CobolPatterns()
        
    async def analyze_field_usage_mcp(self, component: Component, field: Field) -> Dict[str, Any]:
        """Analyze field usage with MCP context."""
        try:
            # Get source code
            source_code = await self._get_source_code(component)
            
            # Analyze usage patterns
            usage_analysis = await self._analyze_usage_patterns(field, source_code)
            
            # Analyze field relationships
            relationships = await self._analyze_field_relationships(field)
            
            # Analyze data flow
            data_flow = await self._analyze_data_flow(field, source_code)
            
            # Generate business insights
            business_insights = await self._generate_business_insights(field, usage_analysis)
            
            return {
                "field_name": field.name,
                "level": field.level,
                "pic_clause": field.pic_clause,
                "data_type": field.data_type,
                "usage_pattern": field.usage_pattern,
                "usage_analysis": usage_analysis,
                "relationships": relationships,
                "data_flow": data_flow,
                "business_insights": business_insights,
                "optimization_suggestions": await self._generate_optimization_suggestions(field, usage_analysis)
            }
            
        except Exception as e:
            logger.error(f"Field analysis failed for {field.name}: {e}")
            return {
                "field_name": field.name,
                "error": str(e),
                "analysis_status": "failed"
            }
    
    async def _get_source_code(self, component: Component) -> str:
        """Get source code for component."""
        try:
            if component.file_path:
                with open(component.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
        except Exception as e:
            logger.warning(f"Could not read source code: {e}")
        return ""
    
    async def _analyze_usage_patterns(self, field: Field, source_code: str) -> Dict[str, Any]:
        """Analyze how field is used in the code."""
        usage_patterns = {
            "read_operations": [],
            "write_operations": [],
            "comparison_operations": [],
            "calculation_operations": [],
            "validation_operations": [],
            "usage_frequency": 0,
            "usage_contexts": []
        }
        
        if not source_code:
            return usage_patterns
        
        lines = source_code.split('\n')
        field_name = field.name
        
        for line_num, line in enumerate(lines, 1):
            line_upper = line.upper()
            
            if field_name.upper() in line_upper:
                usage_patterns["usage_frequency"] += 1
                
                # Analyze operation type
                if self.patterns.is_move_to_field(line, field_name):
                    usage_patterns["write_operations"].append({
                        "line": line_num,
                        "operation": "MOVE TO",
                        "context": line.strip()
                    })
                elif self.patterns.is_move_from_field(line, field_name):
                    usage_patterns["read_operations"].append({
                        "line": line_num,
                        "operation": "MOVE FROM",
                        "context": line.strip()
                    })
                elif self.patterns.is_comparison(line, field_name):
                    usage_patterns["comparison_operations"].append({
                        "line": line_num,
                        "operation": "COMPARISON",
                        "context": line.strip()
                    })
                elif self.patterns.is_calculation(line, field_name):
                    usage_patterns["calculation_operations"].append({
                        "line": line_num,
                        "operation": "CALCULATION",
                        "context": line.strip()
                    })
                elif self.patterns.is_validation(line, field_name):
                    usage_patterns["validation_operations"].append({
                        "line": line_num,
                        "operation": "VALIDATION",
                        "context": line.strip()
                    })
                
                # Store usage context
                usage_patterns["usage_contexts"].append({
                    "line": line_num,
                    "context": line.strip(),
                    "paragraph": self._find_paragraph_context(lines, line_num)
                })
        
        return usage_patterns
    
    async def _analyze_field_relationships(self, field: Field) -> Dict[str, Any]:
        """Analyze relationships with other fields."""
        relationships = {
            "parent_field": None,
            "child_fields": [],
            "redefines": None,
            "occurs_fields": [],
            "level_siblings": []
        }
        
        # Find parent field (lower level number)
        if field.level and field.level != "01":
            try:
                level_num = int(field.level)
                parent_level = None
                
                # Find the appropriate parent level
                if level_num > 1:
                    for check_level in [1, 5, 10, 15, 20, 25, 30, 49]:
                        if check_level < level_num:
                            parent_level = str(check_level).zfill(2)
                
                if parent_level:
                    parent = self.db.query(Field).filter(
                        and_(
                            Field.component_id == field.component_id,
                            Field.level == parent_level
                        )
                    ).first()
                    
                    if parent:
                        relationships["parent_field"] = {
                            "name": parent.name,
                            "level": parent.level,
                            "pic_clause": parent.pic_clause
                        }
            except ValueError:
                pass
        
        # Find child fields (higher level numbers)
        if field.level:
            try:
                level_num = int(field.level)
                children = self.db.query(Field).filter(
                    and_(
                        Field.component_id == field.component_id,
                        Field.level.cast(int) > level_num
                    )
                ).limit(10).all()
                
                relationships["child_fields"] = [
                    {
                        "name": child.name,
                        "level": child.level,
                        "pic_clause": child.pic_clause
                    }
                    for child in children
                ]
            except ValueError:
                pass
        
        # Find level siblings (same level)
        if field.level:
            siblings = self.db.query(Field).filter(
                and_(
                    Field.component_id == field.component_id,
                    Field.level == field.level,
                    Field.id != field.id
                )
            ).limit(5).all()
            
            relationships["level_siblings"] = [
                {
                    "name": sibling.name,
                    "pic_clause": sibling.pic_clause
                }
                for sibling in siblings
            ]
        
        return relationships
    
    async def _analyze_data_flow(self, field: Field, source_code: str) -> Dict[str, Any]:
        """Analyze data flow for the field."""
        data_flow = {
            "input_sources": [],
            "output_destinations": [],
            "transformations": [],
            "flow_pattern": "unknown"
        }
        
        if not source_code:
            return data_flow
        
        lines = source_code.split('\n')
        field_name = field.name.upper()
        
        for line_num, line in enumerate(lines, 1):
            line_upper = line.upper()
            
            if field_name in line_upper:
                # Check for input operations
                if any(keyword in line_upper for keyword in ['ACCEPT', 'READ', 'RECEIVE']):
                    data_flow["input_sources"].append({
                        "operation": "INPUT",
                        "line": line_num,
                        "context": line.strip()
                    })
                
                # Check for output operations
                elif any(keyword in line_upper for keyword in ['DISPLAY', 'WRITE', 'SEND']):
                    data_flow["output_destinations"].append({
                        "operation": "OUTPUT",
                        "line": line_num,
                        "context": line.strip()
                    })
                
                # Check for transformations
                elif any(keyword in line_upper for keyword in ['COMPUTE', 'ADD', 'SUBTRACT', 'MULTIPLY', 'DIVIDE']):
                    data_flow["transformations"].append({
                        "operation": "TRANSFORMATION",
                        "line": line_num,
                        "context": line.strip()
                    })
        
        # Determine flow pattern
        has_input = len(data_flow["input_sources"]) > 0
        has_output = len(data_flow["output_destinations"]) > 0
        has_transform = len(data_flow["transformations"]) > 0
        
        if has_input and has_output and has_transform:
            data_flow["flow_pattern"] = "input-transform-output"
        elif has_input and has_output:
            data_flow["flow_pattern"] = "input-output"
        elif has_input and has_transform:
            data_flow["flow_pattern"] = "input-transform"
        elif has_transform and has_output:
            data_flow["flow_pattern"] = "transform-output"
        elif has_input:
            data_flow["flow_pattern"] = "input-only"
        elif has_output:
            data_flow["flow_pattern"] = "output-only"
        elif has_transform:
            data_flow["flow_pattern"] = "processing-only"
        
        return data_flow
    
    async def _generate_business_insights(self, field: Field, usage_analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Generate business insights for the field."""
        insights = {
            "business_role": "unknown",
            "data_sensitivity": "normal",
            "business_criticality": "medium",
            "usage_recommendations": []
        }
        
        field_name_lower = field.name.lower()
        
        # Determine business role
        if any(keyword in field_name_lower for keyword in ['amt', 'amount', 'price', 'cost', 'total']):
            insights["business_role"] = "financial"
            insights["data_sensitivity"] = "high"
        elif any(keyword in field_name_lower for keyword in ['name', 'addr', 'address', 'phone', 'email']):
            insights["business_role"] = "personal_data"
            insights["data_sensitivity"] = "high"
        elif any(keyword in field_name_lower for keyword in ['id', 'key', 'number', 'code']):
            insights["business_role"] = "identifier"
            insights["business_criticality"] = "high"
        elif any(keyword in field_name_lower for keyword in ['date', 'time', 'timestamp']):
            insights["business_role"] = "temporal"
        elif any(keyword in field_name_lower for keyword in ['flag', 'status', 'indicator']):
            insights["business_role"] = "control"
        elif any(keyword in field_name_lower for keyword in ['qty', 'quantity', 'count']):
            insights["business_role"] = "measurement"
        
        # Generate usage recommendations
        usage_freq = usage_analysis.get("usage_frequency", 0)
        
        if usage_freq == 0:
            insights["usage_recommendations"].append("Field appears unused - consider for removal")
            insights["business_criticality"] = "low"
        elif usage_freq == 1:
            insights["usage_recommendations"].append("Field used only once - verify necessity")
        elif usage_freq > 20:
            insights["usage_recommendations"].append("Heavily used field - ensure proper validation")
            insights["business_criticality"] = "high"
        
        # Check for validation patterns
        if usage_analysis.get("validation_operations"):
            insights["usage_recommendations"].append("Field has validation logic - review rules")
        else:
            insights["usage_recommendations"].append("Consider adding validation for this field")
        
        return insights
    
    async def _generate_optimization_suggestions(self, field: Field, usage_analysis: Dict[str, Any]) -> List[str]:
        """Generate optimization suggestions for the field."""
        suggestions = []
        
        usage_freq = usage_analysis.get("usage_frequency", 0)
        
        # Usage frequency suggestions
        if usage_freq == 0:
            suggestions.append("Remove unused field to reduce memory footprint")
        elif usage_freq == 1:
            suggestions.append("Consider inlining single-use field")
        
        # PIC clause optimization
        if field.pic_clause:
            pic = field.pic_clause.upper()
            if 'X(' in pic and 'X(100)' in pic:
                suggestions.append("Large text field - consider if full size is needed")
            elif '9(' in pic and ')' in pic:
                try:
                    size = int(pic.split('(')[1].split(')')[0])
                    if size > 15:
                        suggestions.append("Large numeric field - verify precision requirements")
                except:
                    pass
        
        # Data type suggestions
        if field.data_type == "ALPHANUMERIC" and not usage_analysis.get("write_operations"):
            suggestions.append("Read-only field could be defined as constant")
        
        # Level structure suggestions
        if field.level == "01" and not usage_analysis.get("child_fields"):
            suggestions.append("Top-level field with no children - consider restructuring")
        
        return suggestions
    
    def _find_paragraph_context(self, lines: List[str], line_num: int) -> str:
        """Find the paragraph context for a line."""
        # Look backwards for paragraph name
        for i in range(line_num - 1, max(0, line_num - 20), -1):
            line = lines[i].strip()
            if line and line.endswith('.') and not line.startswith('*') and len(line.split()) == 1:
                return line.replace('.', '')
        return "UNKNOWN-PARAGRAPH"
    
    def generate_usage_summary(self, usage_analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Generate summary of field usage analysis."""
        total_fields = len(usage_analysis)
        
        summary = {
            "total_fields_analyzed": total_fields,
            "usage_patterns": {
                "input_fields": 0,
                "output_fields": 0,
                "processing_fields": 0,
                "unused_fields": 0
            },
            "optimization_opportunities": 0,
            "high_usage_fields": [],
            "unused_fields": [],
            "recommendations": []
        }
        
        for field_name, analysis in usage_analysis.items():
            usage_freq = analysis.get("usage_analysis", {}).get("usage_frequency", 0)
            
            if usage_freq == 0:
                summary["usage_patterns"]["unused_fields"] += 1
                summary["unused_fields"].append(field_name)
            elif usage_freq > 10:
                summary["high_usage_fields"].append({
                    "name": field_name,
                    "usage_count": usage_freq
                })
            
            # Count optimization opportunities
            if analysis.get("optimization_suggestions"):
                summary["optimization_opportunities"] += len(analysis["optimization_suggestions"])
        
        # Generate recommendations
        if summary["unused_fields"]:
            summary["recommendations"].append("Review and remove unused fields to optimize memory usage")
        
        if summary["optimization_opportunities"] > 0:
            summary["recommendations"].append(f"Found {summary['optimization_opportunities']} optimization opportunities")
        
        if summary["high_usage_fields"]:
            summary["recommendations"].append("Ensure proper validation for heavily used fields")
        
        return summary