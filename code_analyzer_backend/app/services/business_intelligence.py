"""Business Intelligence utilities for the code analyzer backend.

This module provides lightweight analytical functions over the database
models to produce system metrics, per-component insights, prioritization
scores and operational recommendations. The functions are intentionally
small and easy to extend as you implement richer analysis steps later.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.component import Component, Field, Dependency, Analysis
from app.utils.helpers import generate_friendly_name, format_business_purpose

logger = logging.getLogger(__name__)


class BusinessIntelligence:
    """Expose simple BI utilities used by API endpoints and reports.

    Usage:
        bi = BusinessIntelligence(db_session)
        overview = bi.system_overview()
        insights = bi.component_insights(component_id)
        prioritized = bi.prioritize_components(20)
    """

    def __init__(self, db: Session):
        self.db = db

    def system_overview(self) -> Dict[str, Any]:
        """Compute system-wide metrics and return a summary dictionary."""
        components: List[Component] = self.db.query(Component).all()

        total_components = len(components)
        analyzed_components = len([c for c in components if c.status == "analyzed"])
        error_components = len([c for c in components if c.status == "error"])

        total_fields = sum((c.field_count or 0) for c in components)
        total_lines = sum((c.line_count or 0) for c in components)
        total_size = sum((c.file_size or 0) for c in components)

        type_breakdown: Dict[str, int] = {}
        processing_strategies: Dict[str, int] = {}
        llm_enhanced = 0
        chunked_processing = 0

        for c in components:
            t = c.type or "unknown"
            type_breakdown[t] = type_breakdown.get(t, 0) + 1

            meta = c.analysis_metadata or {}
            strat = meta.get("processing_strategy", "unknown")
            processing_strategies[strat] = processing_strategies.get(strat, 0) + 1

            if meta.get("enhanced_by_llm"):
                llm_enhanced += 1
            if meta.get("chunked_processing") or meta.get("processing_strategy") == "chunked":
                chunked_processing += 1

        total_dependencies = self.db.query(Dependency).count()
        missing_dependencies = self.db.query(Dependency).filter(Dependency.is_missing == True).count()

        return {
            "generated_at": datetime.utcnow().isoformat(),
            "total_components": total_components,
            "analyzed_components": analyzed_components,
            "error_components": error_components,
            "total_fields": total_fields,
            "total_lines": total_lines,
            "total_size_mb": round(total_size / 1024 / 1024, 2),
            "type_breakdown": type_breakdown,
            "processing_strategies": processing_strategies,
            "llm_enhanced_components": llm_enhanced,
            "chunked_processing_used": chunked_processing,
            "total_dependencies": total_dependencies,
            "missing_dependencies": missing_dependencies,
            "dependency_resolution_rate": (
                round(((total_dependencies - missing_dependencies) / total_dependencies * 100), 1)
                if total_dependencies > 0
                else 0.0
            ),
        }

    def component_insights(self, component_id: int) -> Dict[str, Any]:
        """Return per-component insights and quick recommendations.

        The returned structure includes basic metrics, issues detected and
        a short list of suggested next steps.
        """
        component: Optional[Component] = (
            self.db.query(Component).filter(Component.id == component_id).first()
        )
        if component is None:
            raise ValueError(f"Component {component_id} not found")

        fields: List[Field] = list(component.fields) if component.fields else []
        outgoing_deps: List[Dependency] = list(component.dependencies_from) if component.dependencies_from else []
        incoming_deps: List[Dependency] = list(component.dependencies_to) if component.dependencies_to else []

        missing_deps = [d for d in outgoing_deps if d.is_missing]

        # Complexity and quality indicators (may be None until implemented)
        complexity = (component.analysis_metadata or {}).get("complexity", {})

        issues: List[str] = []
        recommendations: List[str] = []

        if component.status != "analyzed":
            issues.append("Component not fully analyzed")
            recommendations.append("Re-run analysis for this component to collect complete metrics")

        if missing_deps:
            issues.append(f"{len(missing_deps)} missing dependency references")
            recommendations.append("Upload or link referenced components to resolve missing dependencies")

        if (component.field_count or 0) == 0:
            issues.append("No fields extracted")
            recommendations.append("Verify parser configuration or add copybooks if fields are expected")

        # Suggest friendly business purpose if absent or generic
        business_purpose = component.business_purpose
        if not business_purpose or business_purpose.lower().startswith("business logic component"):
            suggested = generate_friendly_name(component.name or component.filename or "component", component.type or "program")
            recommendations.append(f"Set business purpose; suggested: '{suggested}'")

        # Complexity-based recommendations
        if complexity:
            cc = complexity.get("cyclomatic_complexity") or complexity.get("cyclomatic")
            if cc and isinstance(cc, (int, float)) and cc > 30:
                issues.append("High cyclomatic complexity")
                recommendations.append("Consider refactoring or splitting this component into smaller units")

        # Construct insight summary
        insight = {
            "component": {
                "id": component.id,
                "name": component.name,
                "type": component.type,
                "filename": component.filename,
                "status": component.status,
                "business_purpose": format_business_purpose(business_purpose),
                "metrics": {
                    "fields": component.field_count or len(fields),
                    "lines": component.line_count or 0,
                    "file_size_bytes": component.file_size or 0,
                },
            },
            "fields_sample": [
                {"name": f.name, "level": f.level, "pic": f.pic_clause}
                for f in fields[:20]
            ],
            "dependencies": {
                "outgoing_count": len(outgoing_deps),
                "incoming_count": len(incoming_deps),
                "missing": [d.reference_name for d in missing_deps][:20],
            },
            "complexity": complexity,
            "issues": issues,
            "recommendations": recommendations,
            "generated_at": datetime.utcnow().isoformat(),
        }

        return insight

    def prioritize_components(self, top_n: int = 20) -> List[Dict[str, Any]]:
        """Score and rank components for manual review or modernization.

        Scoring is intentionally simple and combines missing dependencies,
        field count, analysis status and an optional complexity score. Higher
        score means higher priority.
        """
        components: List[Component] = self.db.query(Component).all()

        scored: List[Tuple[Component, float]] = []

        for c in components:
            score = 0.0
            # Missing dependencies strongly increase priority
            outgoing = list(c.dependencies_from) if c.dependencies_from else []
            missing = len([d for d in outgoing if d.is_missing])
            score += missing * 8.0

            # Components with many fields are often more valuable/complex
            score += (c.field_count or 0) / 5.0

            # Unanalyzed or error components get a boost
            if c.status != "analyzed":
                score += 5.0

            # Use complexity if present
            comp_meta = c.analysis_metadata or {}
            complexity = comp_meta.get("complexity", {})
            cyclomatic = complexity.get("cyclomatic_complexity") or complexity.get("cyclomatic")
            if isinstance(cyclomatic, (int, float)):
                score += min(cyclomatic / 5.0, 20.0)

            # Preference for components without clear business purpose
            bp = (c.business_purpose or "").strip()
            if not bp or bp.lower().startswith("business logic component"):
                score += 2.0

            scored.append((c, score))

        scored.sort(key=lambda t: t[1], reverse=True)

        prioritized = []
        for comp, score in scored[:top_n]:
            prioritized.append(
                {
                    "id": comp.id,
                    "name": comp.name,
                    "type": comp.type,
                    "filename": comp.filename,
                    "status": comp.status,
                    "score": round(score, 2),
                    "fields": comp.field_count or 0,
                    "lines": comp.line_count or 0,
                    "missing_dependencies": len([d for d in (comp.dependencies_from or []) if d.is_missing]),
                }
            )

        return prioritized

    def generate_recommendations(self) -> List[str]:
        """Produce a small set of system-level recommendations.

        This inspects high-level metrics and returns a short list of
        actionable recommendations.
        """
        overview = self.system_overview()
        recs: List[str] = []

        if overview["missing_dependencies"] > 0:
            recs.append(f"Resolve {overview['missing_dependencies']} missing dependency references to improve completeness")

        if overview["analyzed_components"] / overview["total_components"] * 100 < 90 if overview["total_components"] > 0 else False:
            recs.append("Increase successful analysis rate (target >= 90%) by adjusting parser settings or reprocessing failed files")

        if overview["total_size_mb"] > 200:
            recs.append("Large codebase detected - consider batch/chunk processing or archiving old artifacts")

        if overview["llm_enhanced_components"] < overview["total_components"] * 0.5:
            recs.append("Consider enabling LLM-based business purpose enrichment for more components")

        # Add a general housekeeping recommendation
        recs.append("Regularly export component reports and track dependency resolution progress")

        return recs


def generate_insights(data: Dict[str, Any]) -> Dict[str, Any]:
    """Compatibility shim used by some callers expecting a simple function.

    Delegates to BusinessIntelligence when a DB session is provided in the
    `data` dict under the `db` key. Otherwise returns a minimal placeholder.
    """
    db = data.get("db")
    if isinstance(db, Session):
        bi = BusinessIntelligence(db)
        return {"system_overview": bi.system_overview(), "recommendations": bi.generate_recommendations()}

    # Fallback: minimal insights
    return {"insights": [], "note": "No DB session provided"}

