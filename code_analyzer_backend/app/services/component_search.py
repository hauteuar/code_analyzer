# app/services/component_search.py
import logging
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func

from app.models.component import Component, Field, Dependency

logger = logging.getLogger(__name__)

class ComponentSearch:
    """Search components with MCP integration."""
    
    def __init__(self, db: Session):
        self.db = db
        
    async def search_mcp(self, query: str, component_type: Optional[str] = None, business_area: Optional[str] = None) -> Dict[str, Any]:
        """Search components using MCP context."""
        try:
            # Build search query
            search_query = self.db.query(Component)
            
            # Text search across multiple fields
            if query:
                search_terms = query.lower().split()
                for term in search_terms:
                    search_query = search_query.filter(
                        or_(
                            func.lower(Component.name).contains(term),
                            func.lower(Component.business_purpose).contains(term),
                            func.lower(Component.filename).contains(term)
                        )
                    )
            
            # Filter by component type
            if component_type:
                search_query = search_query.filter(Component.type == component_type)
            
            # Filter by business area (in business_purpose)
            if business_area:
                search_query = search_query.filter(
                    func.lower(Component.business_purpose).contains(business_area.lower())
                )
            
            components = search_query.all()
            
            # Enhance results with additional context
            enhanced_results = []
            for component in components:
                result = {
                    "id": component.id,
                    "name": component.name,
                    "type": component.type,
                    "filename": component.filename,
                    "business_purpose": component.business_purpose,
                    "status": component.status,
                    "metrics": {
                        "line_count": component.line_count,
                        "field_count": component.field_count,
                        "file_size": component.file_size
                    },
                    "match_relevance": self._calculate_relevance(component, query),
                    "field_matches": await self._find_field_matches(component, query),
                    "dependency_info": {
                        "outgoing_count": len(component.dependencies_from),
                        "incoming_count": len(component.dependencies_to),
                        "missing_count": len([d for d in component.dependencies_from if d.is_missing])
                    }
                }
                enhanced_results.append(result)
            
            # Sort by relevance
            enhanced_results.sort(key=lambda x: x["match_relevance"], reverse=True)
            
            return {
                "query": query,
                "filters": {
                    "component_type": component_type,
                    "business_area": business_area
                },
                "total_results": len(enhanced_results),
                "results": enhanced_results
            }
            
        except Exception as e:
            logger.error(f"Component search failed: {e}")
            return {
                "error": str(e),
                "query": query,
                "total_results": 0,
                "results": []
            }
    
    def _calculate_relevance(self, component: Component, query: str) -> float:
        """Calculate search relevance score."""
        if not query:
            return 0.5
        
        score = 0.0
        query_lower = query.lower()
        
        # Name match (highest weight)
        if query_lower in component.name.lower():
            score += 1.0
        
        # Business purpose match
        if component.business_purpose and query_lower in component.business_purpose.lower():
            score += 0.7
        
        # Filename match
        if component.filename and query_lower in component.filename.lower():
            score += 0.5
        
        # Exact matches get bonus
        if component.name.lower() == query_lower:
            score += 0.5
        
        # Status bonus (analyzed components are more relevant)
        if component.status == "analyzed":
            score += 0.2
        
        return min(score, 2.0)  # Cap at 2.0
    
    async def _find_field_matches(self, component: Component, query: str) -> List[Dict[str, Any]]:
        """Find fields that match the search query."""
        if not query:
            return []
        
        query_lower = query.lower()
        matches = []
        
        for field in component.fields[:10]:  # Limit to first 10 fields
            if (query_lower in field.name.lower() or 
                (field.business_purpose and query_lower in field.business_purpose.lower())):
                matches.append({
                    "field_name": field.name,
                    "level": field.level,
                    "business_purpose": field.business_purpose,
                    "match_type": "field_name" if query_lower in field.name.lower() else "business_purpose"
                })
        
        return matches