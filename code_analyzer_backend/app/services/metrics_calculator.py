# app/services/metrics_calculator.py
import logging
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.component import Component, Field, Dependency, Analysis

logger = logging.getLogger(__name__)

class MetricsCalculator:
    """Calculate various code metrics with MCP integration."""
    
    def __init__(self, db: Session):
        self.db = db
        
    async def calculate_mcp(self, metric_type: str, scope: str) -> Dict[str, Any]:
        """Calculate metrics using MCP context."""
        try:
            if metric_type == "complexity":
                return await self._calculate_complexity_metrics(scope)
            elif metric_type == "maintainability":
                return await self._calculate_maintainability_metrics(scope)
            elif metric_type == "testability":
                return await self._calculate_testability_metrics(scope)
            elif metric_type == "coupling":
                return await self._calculate_coupling_metrics(scope)
            else:
                raise ValueError(f"Unknown metric type: {metric_type}")
                
        except Exception as e:
            logger.error(f"Metrics calculation failed: {e}")
            return {
                "error": str(e),
                "metric_type": metric_type,
                "scope": scope
            }
    
    async def _calculate_complexity_metrics(self, scope: str) -> Dict[str, Any]:
        """Calculate complexity metrics."""
        components = self._get_components_by_scope(scope)
        
        metrics = {
            "metric_type": "complexity",
            "scope": scope,
            "total_components": len(components),
            "complexity_distribution": {"low": 0, "medium": 0, "high": 0, "very_high": 0},
            "average_cyclomatic_complexity": 0,
            "highest_complexity_components": [],
            "recommendations": []
        }
        
        total_cc = 0
        complexity_scores = []
        
        for component in components:
            if component.analysis_metadata and "complexity" in component.analysis_metadata:
                complexity_data = component.analysis_metadata["complexity"]
                cc = complexity_data.get("cyclomatic_complexity", 1)
                complexity_level = complexity_data.get("complexity_level", "low").lower()
                
                total_cc += cc
                complexity_scores.append({
                    "component_name": component.name,
                    "cyclomatic_complexity": cc,
                    "complexity_level": complexity_level,
                    "statement_count": complexity_data.get("statement_count", 0)
                })
                
                metrics["complexity_distribution"][complexity_level] += 1
            else:
                metrics["complexity_distribution"]["low"] += 1
        
        if complexity_scores:
            metrics["average_cyclomatic_complexity"] = round(total_cc / len(complexity_scores), 2)
            
            # Sort by complexity and get top 5
            complexity_scores.sort(key=lambda x: x["cyclomatic_complexity"], reverse=True)
            metrics["highest_complexity_components"] = complexity_scores[:5]
        
        # Generate recommendations
        high_complex_ratio = (metrics["complexity_distribution"]["high"] + 
                            metrics["complexity_distribution"]["very_high"]) / metrics["total_components"]
        
        if high_complex_ratio > 0.3:
            metrics["recommendations"].append("High complexity ratio detected - consider refactoring")
        
        if metrics["average_cyclomatic_complexity"] > 15:
            metrics["recommendations"].append("Average complexity is high - review coding standards")
        
        return metrics
    
    async def _calculate_maintainability_metrics(self, scope: str) -> Dict[str, Any]:
        """Calculate maintainability metrics."""
        components = self._get_components_by_scope(scope)
        
        metrics = {
            "metric_type": "maintainability",
            "scope": scope,
            "total_components": len(components),
            "maintainability_index": 0,
            "documentation_coverage": 0,
            "code_duplication": 0,
            "naming_consistency": 0,
            "maintainability_factors": {
                "well_documented": 0,
                "consistent_naming": 0,
                "low_complexity": 0,
                "clear_structure": 0
            },
            "recommendations": []
        }
        
        documented_count = 0
        consistent_naming_count = 0
        low_complexity_count = 0
        total_lines = 0
        
        for component in components:
            total_lines += component.line_count or 0
            
            # Documentation check
            if component.business_purpose and len(component.business_purpose) > 20:
                documented_count += 1
                metrics["maintainability_factors"]["well_documented"] += 1
            
            # Naming consistency (simplified check)
            if self._check_naming_consistency(component):
                consistent_naming_count += 1
                metrics["maintainability_factors"]["consistent_naming"] += 1
            
            # Complexity check
            if component.analysis_metadata and "complexity" in component.analysis_metadata:
                complexity_level = component.analysis_metadata["complexity"].get("complexity_level", "high").lower()
                if complexity_level in ["low", "medium"]:
                    low_complexity_count += 1
                    metrics["maintainability_factors"]["low_complexity"] += 1
            
            # Structure check (based on field organization)
            if self._check_code_structure(component):
                metrics["maintainability_factors"]["clear_structure"] += 1
        
        # Calculate indices
        if metrics["total_components"] > 0:
            metrics["documentation_coverage"] = round((documented_count / metrics["total_components"]) * 100, 1)
            metrics["naming_consistency"] = round((consistent_naming_count / metrics["total_components"]) * 100, 1)
            
            # Simple maintainability index calculation
            maintainability_score = (
                metrics["documentation_coverage"] * 0.3 +
                metrics["naming_consistency"] * 0.2 +
                (low_complexity_count / metrics["total_components"]) * 100 * 0.3 +
                (metrics["maintainability_factors"]["clear_structure"] / metrics["total_components"]) * 100 * 0.2
            )
            metrics["maintainability_index"] = round(maintainability_score, 1)
        
        # Generate recommendations
        if metrics["documentation_coverage"] < 60:
            metrics["recommendations"].append("Improve documentation coverage")
        
        if metrics["naming_consistency"] < 70:
            metrics["recommendations"].append("Standardize naming conventions")
        
        if metrics["maintainability_index"] < 60:
            metrics["recommendations"].append("Overall maintainability needs improvement")
        
        return metrics
    
    async def _calculate_testability_metrics(self, scope: str) -> Dict[str, Any]:
        """Calculate testability metrics."""
        components = self._get_components_by_scope(scope)
        
        metrics = {
            "metric_type": "testability",
            "scope": scope,
            "total_components": len(components),
            "testability_score": 0,
            "testability_factors": {
                "low_coupling": 0,
                "clear_interfaces": 0,
                "deterministic_logic": 0,
                "isolated_dependencies": 0
            },
            "hard_to_test_components": [],
            "recommendations": []
        }
        
        testable_components = 0
        
        for component in components:
            testability_score = 0
            issues = []
            
            # Check coupling (dependency count)
            dependency_count = len(component.dependencies_from)
            if dependency_count <= 3:
                testability_score += 1
                metrics["testability_factors"]["low_coupling"] += 1
            else:
                issues.append(f"High coupling ({dependency_count} dependencies)")
            
            # Check for clear interfaces (simplified)
            if component.type in ["program", "procedure"] and component.fields:
                # Has defined data structures
                testability_score += 1
                metrics["testability_factors"]["clear_interfaces"] += 1
            else:
                issues.append("Unclear interfaces")
            
            # Check for deterministic logic (based on complexity)
            if component.analysis_metadata and "complexity" in component.analysis_metadata:
                complexity_level = component.analysis_metadata["complexity"].get("complexity_level", "high").lower()
                if complexity_level in ["low", "medium"]:
                    testability_score += 1
                    metrics["testability_factors"]["deterministic_logic"] += 1
                else:
                    issues.append("High complexity affects testability")
            
            # Check for isolated dependencies
            missing_deps = len([d for d in component.dependencies_from if d.is_missing])
            if missing_deps == 0:
                testability_score += 1
                metrics["testability_factors"]["isolated_dependencies"] += 1
            else:
                issues.append(f"{missing_deps} missing dependencies")
            
            if testability_score >= 3:
                testable_components += 1
            elif issues:
                metrics["hard_to_test_components"].append({
                    "component_name": component.name,
                    "testability_score": testability_score,
                    "issues": issues
                })
        
        # Calculate overall testability score
        if metrics["total_components"] > 0:
            metrics["testability_score"] = round((testable_components / metrics["total_components"]) * 100, 1)
        
        # Generate recommendations
        if metrics["testability_score"] < 60:
            metrics["recommendations"].append("Improve component isolation and reduce coupling")
        
        if len(metrics["hard_to_test_components"]) > metrics["total_components"] * 0.4:
            metrics["recommendations"].append("Focus on simplifying complex components")
        
        return metrics
    
    async def _calculate_coupling_metrics(self, scope: str) -> Dict[str, Any]:
        """Calculate coupling metrics."""
        components = self._get_components_by_scope(scope)
        
        metrics = {
            "metric_type": "coupling",
            "scope": scope,
            "total_components": len(components),
            "average_coupling": 0,
            "coupling_distribution": {"low": 0, "medium": 0, "high": 0},
            "highly_coupled_components": [],
            "coupling_analysis": {
                "total_dependencies": 0,
                "missing_dependencies": 0,
                "circular_dependencies": 0
            },
            "recommendations": []
        }
        
        total_dependencies = 0
        coupling_scores = []
        
        for component in components:
            outgoing_deps = len(component.dependencies_from)
            incoming_deps = len(component.dependencies_to)
            coupling_score = outgoing_deps + incoming_deps
            
            total_dependencies += outgoing_deps
            coupling_scores.append({
                "component_name": component.name,
                "outgoing_dependencies": outgoing_deps,
                "incoming_dependencies": incoming_deps,
                "total_coupling": coupling_score
            })
            
            # Categorize coupling level
            if coupling_score <= 2:
                metrics["coupling_distribution"]["low"] += 1
            elif coupling_score <= 5:
                metrics["coupling_distribution"]["medium"] += 1
            else:
                metrics["coupling_distribution"]["high"] += 1
                metrics["highly_coupled_components"].append({
                    "component_name": component.name,
                    "coupling_score": coupling_score,
                    "outgoing": outgoing_deps,
                    "incoming": incoming_deps
                })
        
        # Calculate averages
        if coupling_scores:
            total_coupling = sum(score["total_coupling"] for score in coupling_scores)
            metrics["average_coupling"] = round(total_coupling / len(coupling_scores), 2)
        
        # Analyze dependency health
        metrics["coupling_analysis"]["total_dependencies"] = total_dependencies
        metrics["coupling_analysis"]["missing_dependencies"] = self.db.query(Dependency).filter(
            Dependency.is_missing == True
        ).count()
        
        # Generate recommendations
        high_coupling_ratio = metrics["coupling_distribution"]["high"] / metrics["total_components"]
        if high_coupling_ratio > 0.2:
            metrics["recommendations"].append("High coupling detected - consider component refactoring")
        
        if metrics["coupling_analysis"]["missing_dependencies"] > 0:
            metrics["recommendations"].append("Resolve missing dependencies to improve system stability")
        
        if metrics["average_coupling"] > 5:
            metrics["recommendations"].append("Average coupling is high - review component boundaries")
        
        return metrics
    
    def _get_components_by_scope(self, scope: str) -> List[Component]:
        """Get components based on scope."""
        if scope == "system":
            return self.db.query(Component).all()
        elif scope == "component":
            # For component scope, return only analyzed components
            return self.db.query(Component).filter(Component.status == "analyzed").all()
        elif scope == "module":
            # Group by type for module scope
            return self.db.query(Component).filter(Component.type.in_(["program", "procedure"])).all()
        else:
            return self.db.query(Component).all()
    
    def _check_naming_consistency(self, component: Component) -> bool:
        """Check if component follows consistent naming conventions."""
        # Simplified naming consistency check
        name = component.name.upper()
        
        # Check for consistent patterns
        has_consistent_structure = (
            '-' in name or '_' in name or  # Has separators
            len([c for c in name if c.isalpha()]) > len([c for c in name if c.isdigit()])  # More letters than numbers
        )
        
        return has_consistent_structure
    
    def _check_code_structure(self, component: Component) -> bool:
        """Check if component has clear code structure."""
        # Simplified structure check based on field organization
        fields = component.fields
        
        if not fields:
            return True  # No fields to organize
        
        # Check if fields are properly leveled
        level_01_count = len([f for f in fields if f.level == "01"])
        total_fields = len(fields)
        
        # Good structure has reasonable ratio of group items to elementary items
        return level_01_count > 0 and (level_01_count / total_fields) <= 0.5        if component_id:
            data = await generator.export_component_json(component_id, include_source)
        else:
            data = await generator.export_system_json(include_source)
        
        filename = f"analysis_export_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        
        return Response(
            content=json.dumps(data, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"JSON export failed: {str(e)}")

@router.get("/markdown")
async def export_markdown(
    component_id: Optional[int] = None,
    include_dependencies: bool = True,
    include_field_details: bool = True,
    db: Session = Depends(get_db)
):
    """Export analysis results as Markdown."""
    try:
        generator = ReportGenerator(db)
        
        if component_id:
            markdown_content = await generator.export_component_markdown(
                component_id, include_dependencies, include_field_details
            )
        else:
            markdown_content = await generator.export_system_markdown(
                include_dependencies, include_field_details
            )
        
        filename = f"analysis_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.md"
        
        return Response(
            content=markdown_content,
            media_type="text/markdown",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Markdown export failed: {str(e)}")

@router.get("/csv/fields")
async def export_fields_csv(
    component_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Export field matrix as CSV."""
    try:
        query = db.query(Field)
        if component_id:
            query = query.filter(Field.component_id == component_id)
        
        fields = query.all()
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow([
            "Component Name", "Field Name", "Level", "PIC Clause", 
            "Data Type", "Usage Pattern", "Business Purpose", "Line Number"
        ])
        
        # Data
        for field in fields:
            writer.writerow([
                field.component.name if field.component else "Unknown",
                field.name,
                field.level,
                field.pic_clause,
                field.data_type,
                field.usage_pattern,
                field.business_purpose,
                field.line_number
            ])
        
        filename = f"fields_export_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"
        
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CSV export failed: {str(e)}")

@router.get("/oracle/ddl")
async def export_oracle_ddl(
    component_id: int,
    table_prefix: str = "",
    db: Session = Depends(get_db)
):
    """Export component fields as Oracle DDL."""
    try:
        component = db.query(Component).filter(Component.id == component_id).first()
        if not component:
            raise HTTPException(status_code=404, detail="Component not found")
        
        generator = ReportGenerator(db)
        ddl_content = await generator.generate_oracle_ddl(component, table_prefix)
        
        filename = f"{component.name.replace('-', '_')}_ddl.sql"
        
        return Response(
            content=ddl_content,
            media_type="text/plain",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Oracle DDL export failed: {str(e)}")

# app/services/report_generator.py