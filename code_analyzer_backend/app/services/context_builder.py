# app/services/context_builder.py
import logging
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.models.component import Component, Field, Dependency, Analysis, ChatHistory
from app.services.agentic_analyzer import AnalysisContext

logger = logging.getLogger(__name__)

class ContextBuilder:
    """Build rich context for MCP and agentic analysis."""
    
    def __init__(self):
        self.business_domains = {
            "accounting": ["acct", "ledger", "balance", "invoice", "payment"],
            "customer": ["cust", "client", "customer", "account", "profile"],
            "inventory": ["item", "stock", "inventory", "product", "warehouse"],
            "order": ["order", "purchase", "sale", "transaction", "billing"],
            "employee": ["emp", "staff", "payroll", "hr", "employee"],
            "reporting": ["rpt", "report", "summary", "analysis", "dashboard"],
            "interface": ["interface", "api", "connector", "bridge", "gateway"],
            "utility": ["util", "common", "helper", "tool", "service"],
            "batch": ["batch", "job", "process", "routine", "scheduler"]
        }
    
    async def build_component_context(self, db: Session, component: Component, analysis_type: str = "general") -> AnalysisContext:
        """Build comprehensive context for component analysis."""
        try:
            # Get source code
            source_code = await self._get_source_code(component)
            
            # Get component fields
            fields = db.query(Field).filter(Field.component_id == component.id).all()
            
            # Get dependencies
            dependencies = db.query(Dependency).filter(
                or_(
                    Dependency.from_component_id == component.id,
                    Dependency.to_component_id == component.id
                )
            ).all()
            
            # Get related components
            related_components = await self._get_related_components(db, component, dependencies)
            
            # Determine business domain
            business_domain = self._determine_business_domain(component, fields)
            
            # Get analysis history
            analysis_history = db.query(Analysis).filter(
                Analysis.component_id == component.id
            ).order_by(Analysis.created_at.desc()).limit(5).all()
            
            # Get conversation context (if available)
            conversation_context = await self._get_conversation_context(db, component.id)
            
            # Build user intent from analysis type
            user_intent = self._build_user_intent(analysis_type)
            
            return AnalysisContext(
                component=component,
                source_code=source_code,
                fields=fields,
                dependencies=dependencies,
                related_components=related_components,
                business_domain=business_domain,
                analysis_history=analysis_history,
                user_intent=user_intent,
                conversation_context=conversation_context
            )
            
        except Exception as e:
            logger.error(f"Error building context for component {component.id}: {e}")
            # Return minimal context
            return AnalysisContext(
                component=component,
                source_code="",
                fields=[],
                dependencies=[],
                related_components=[],
                business_domain="unknown",
                analysis_history=[],
                user_intent=analysis_type,
                conversation_context=[]
            )
    
    async def _get_source_code(self, component: Component) -> str:
        """Get source code for component."""
        try:
            if component.file_path:
                with open(component.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
        except Exception as e:
            logger.warning(f"Could not read source code for {component.name}: {e}")
        return ""
    
    async def _get_related_components(self, db: Session, component: Component, dependencies: List[Dependency]) -> List[Component]:
        """Get components related through dependencies."""
        related_ids = set()
        
        for dep in dependencies:
            if dep.from_component_id and dep.from_component_id != component.id:
                related_ids.add(dep.from_component_id)
            if dep.to_component_id and dep.to_component_id != component.id:
                related_ids.add(dep.to_component_id)
        
        if related_ids:
            return db.query(Component).filter(Component.id.in_(related_ids)).limit(10).all()
        return []
    
    def _determine_business_domain(self, component: Component, fields: List[Field]) -> str:
        """Determine business domain from component and field names."""
        text_to_analyze = f"{component.name} {component.business_purpose or ''}"
        text_to_analyze += " " + " ".join([f.name for f in fields[:10]])
        text_to_analyze = text_to_analyze.lower()
        
        domain_scores = {}
        for domain, keywords in self.business_domains.items():
            score = sum(1 for keyword in keywords if keyword in text_to_analyze)
            if score > 0:
                domain_scores[domain] = score
        
        if domain_scores:
            return max(domain_scores, key=domain_scores.get)
        return "general"
    
    async def _get_conversation_context(self, db: Session, component_id: int) -> List[Dict[str, str]]:
        """Get recent conversation context for component."""
        try:
            recent_chats = db.query(ChatHistory).filter(
                ChatHistory.selected_component_id == component_id
            ).order_by(ChatHistory.created_at.desc()).limit(6).all()
            
            return [
                {
                    "sender": chat.sender,
                    "message": chat.message,
                    "timestamp": chat.created_at.isoformat() if chat.created_at else ""
                }
                for chat in reversed(recent_chats)
            ]
        except Exception as e:
            logger.warning(f"Could not get conversation context: {e}")
            return []
    
    def _build_user_intent(self, analysis_type: str) -> str:
        """Build user intent description from analysis type."""
        intent_map = {
            "business_logic": "Understand the business purpose and logic of this component",
            "complexity": "Assess the complexity and maintainability of this code",
            "modernization": "Plan modernization strategy for this legacy component",
            "dependencies": "Analyze component relationships and dependencies",
            "field_usage": "Understand how data fields are used in this component",
            "general": "Provide general analysis and insights about this component"
        }
        return intent_map.get(analysis_type, "Analyze this component")