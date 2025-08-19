# app/api/chat.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import uuid
import logging

from app.database.connection import get_db
from app.models.component import Component, ChatHistory
from app.services.mcp_agent import mcp_agent
from app.services.agentic_analyzer import AgenticAnalyzer
from app.services.context_builder import ContextBuilder
from app.utils.llm_client import LLMClient

logger = logging.getLogger(__name__)

router = APIRouter()

class ChatMessage(BaseModel):
    message: str
    context_type: str = "general"
    selected_component_id: Optional[int] = None
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    context_used: Dict[str, Any]
    analysis_performed: bool = False
    suggested_actions: List[str] = []
    confidence: int = 85

@router.post("/message", response_model=ChatResponse)
async def send_chat_message(
    chat_message: ChatMessage,
    db: Session = Depends(get_db)
):
    """Send message to chat system with MCP and agentic analysis."""
    try:
        # Generate session ID if not provided
        session_id = chat_message.session_id or str(uuid.uuid4())
        
        # Store user message
        user_chat = ChatHistory(
            session_id=session_id,
            message=chat_message.message,
            sender="user",
            context_type=chat_message.context_type,
            selected_component_id=chat_message.selected_component_id
        )
        db.add(user_chat)
        db.commit()
        
        # Build context for response
        context = await _build_chat_context(db, chat_message)
        
        # Generate agentic response
        response_data = await _generate_agentic_response(db, chat_message, context)
        
        # Store assistant response
        assistant_chat = ChatHistory(
            session_id=session_id,
            message=response_data["response"],
            sender="assistant",
            context_type=chat_message.context_type,
            selected_component_id=chat_message.selected_component_id,
            response_metadata=response_data.get("metadata", {})
        )
        db.add(assistant_chat)
        db.commit()
        
        return ChatResponse(
            response=response_data["response"],
            context_used=context,
            analysis_performed=response_data.get("analysis_performed", False),
            suggested_actions=response_data.get("suggested_actions", []),
            confidence=response_data.get("confidence", 85)
        )
        
    except Exception as e:
        logger.error(f"Chat message processing failed: {e}")
        raise HTTPException(status_code=500, detail=f"Chat processing failed: {str(e)}")

@router.get("/history/{session_id}")
async def get_chat_history(
    session_id: str,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """Get chat history for a session."""
    try:
        history = db.query(ChatHistory).filter(
            ChatHistory.session_id == session_id
        ).order_by(ChatHistory.created_at.desc()).limit(limit).all()
        
        return {
            "session_id": session_id,
            "messages": [
                {
                    "id": chat.id,
                    "message": chat.message,
                    "sender": chat.sender,
                    "context_type": chat.context_type,
                    "selected_component_id": chat.selected_component_id,
                    "created_at": chat.created_at.isoformat() if chat.created_at else None,
                    "metadata": chat.response_metadata
                }
                for chat in reversed(history)
            ]
        }
        
    except Exception as e:
        logger.error(f"Error retrieving chat history: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve chat history")

@router.post("/context")
async def build_chat_context(
    selected_component_id: Optional[int] = None,
    context_type: str = "general",
    db: Session = Depends(get_db)
):
    """Build context for chat system."""
    try:
        context_builder = ContextBuilder()
        
        if selected_component_id:
            component = db.query(Component).filter(Component.id == selected_component_id).first()
            if component:
                analysis_context = await context_builder.build_component_context(db, component, context_type)
                
                return {
                    "component_context": {
                        "name": component.name,
                        "type": component.type,
                        "business_purpose": component.business_purpose,
                        "field_count": len(analysis_context.fields),
                        "dependency_count": len(analysis_context.dependencies),
                        "business_domain": analysis_context.business_domain
                    },
                    "available_actions": _get_available_actions(component, context_type),
                    "suggested_questions": _get_suggested_questions(component, context_type)
                }
        
        return {
            "component_context": None,
            "available_actions": ["upload_files", "search_components", "view_dashboard"],
            "suggested_questions": [
                "What components have been uploaded?",
                "Show me the system overview",
                "What are the main business areas covered?"
            ]
        }
        
    except Exception as e:
        logger.error(f"Error building chat context: {e}")
        raise HTTPException(status_code=500, detail="Failed to build chat context")

async def _build_chat_context(db: Session, chat_message: ChatMessage) -> Dict[str, Any]:
    """Build comprehensive context for chat response."""
    context = {
        "message": chat_message.message,
        "context_type": chat_message.context_type,
        "component_context": None,
        "system_context": {}
    }
    
    # Add component context if selected
    if chat_message.selected_component_id:
        component = db.query(Component).filter(Component.id == chat_message.selected_component_id).first()
        if component:
            context_builder = ContextBuilder()
            analysis_context = await context_builder.build_component_context(db, component)
            
            context["component_context"] = {
                "component": {
                    "id": component.id,
                    "name": component.name,
                    "type": component.type,
                    "business_purpose": component.business_purpose,
                    "status": component.status
                },
                "fields_count": len(analysis_context.fields),
                "dependencies_count": len(analysis_context.dependencies),
                "business_domain": analysis_context.business_domain,
                "recent_analysis": [a.analysis_type for a in analysis_context.analysis_history[-3:]]
            }
    
    # Add system context
    total_components = db.query(Component).count()
    analyzed_components = db.query(Component).filter(Component.status == "analyzed").count()
    
    context["system_context"] = {
        "total_components": total_components,
        "analyzed_components": analyzed_components,
        "analysis_completion": (analyzed_components / total_components * 100) if total_components > 0 else 0
    }
    
    return context

async def _generate_agentic_response(db: Session, chat_message: ChatMessage, context: Dict[str, Any]) -> Dict[str, Any]:
    """Generate intelligent response using agentic analysis."""
    try:
        llm_client = LLMClient()
        
        # Determine if this requires component analysis
        analysis_keywords = ["analyze", "business purpose", "dependencies", "fields", "modernize", "complexity"]
        needs_analysis = any(keyword in chat_message.message.lower() for keyword in analysis_keywords)
        
        response_data = {
            "response": "",
            "analysis_performed": False,
            "suggested_actions": [],
            "confidence": 85,
            "metadata": {}
        }
        
        if needs_analysis and chat_message.selected_component_id:
            # Perform agentic analysis
            component = db.query(Component).filter(Component.id == chat_message.selected_component_id).first()
            if component:
                analyzer = AgenticAnalyzer(db, llm_client)
                context_builder = ContextBuilder()
                
                # Build analysis context with conversation history
                analysis_context = await context_builder.build_component_context(db, component)
                analysis_context.user_intent = chat_message.message
                analysis_context.conversation_context = await _get_recent_conversation(db, chat_message.selected_component_id)
                
                # Determine analysis type from message
                analysis_type = _determine_analysis_type(chat_message.message)
                
                # Perform analysis
                analysis_result = await analyzer.analyze_with_context(component, analysis_context, analysis_type)
                
                # Generate response based on analysis
                response_data["response"] = await _format_analysis_response(analysis_result, chat_message.message)
                response_data["analysis_performed"] = True
                response_data["confidence"] = analysis_result.get("confidence", 85)
                response_data["metadata"] = {"analysis_type": analysis_type, "analysis_result": analysis_result}
                
                # Generate suggested actions
                response_data["suggested_actions"] = _generate_suggested_actions(analysis_result, component)
        else:
            # Generate general conversational response
            response_data["response"] = await _generate_conversational_response(llm_client, chat_message, context)
            response_data["suggested_actions"] = _get_general_suggestions(context)
        
        return response_data
        
    except Exception as e:
        logger.error(f"Error generating agentic response: {e}")
        return {
            "response": "I apologize, but I encountered an error while processing your request. Please try again or rephrase your question.",
            "analysis_performed": False,
            "confidence": 0,
            "metadata": {"error": str(e)}
        }

async def _get_recent_conversation(db: Session, component_id: int) -> List[Dict[str, str]]:
    """Get recent conversation for component."""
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

def _determine_analysis_type(message: str) -> str:
    """Determine analysis type from user message."""
    message_lower = message.lower()
    
    if any(word in message_lower for word in ["business", "purpose", "logic", "rules"]):
        return "business_logic"
    elif any(word in message_lower for word in ["field", "data", "variable", "usage"]):
        return "field_usage"
    elif any(word in message_lower for word in ["dependency", "call", "copy", "relationship"]):
        return "dependencies"
    elif any(word in message_lower for word in ["modernize", "migrate", "update", "cloud"]):
        return "modernization"
    elif any(word in message_lower for word in ["complexity", "quality", "maintainability"]):
        return "complexity"
    else:
        return "business_logic"

async def _format_analysis_response(analysis_result: Dict[str, Any], user_message: str) -> str:
    """Format analysis result into conversational response."""
    analysis_type = analysis_result.get("analysis_type", "general")
    
    if "error" in analysis_result:
        return f"I encountered an issue while analyzing this component: {analysis_result['error']}"
    
    response_parts = []
    
    # Business logic analysis
    if analysis_type == "business_logic":
        if "business_purpose" in analysis_result:
            response_parts.append(f"**Business Purpose**: {analysis_result['business_purpose']}")
        
        if "business_rules" in analysis_result and analysis_result["business_rules"]:
            rules = analysis_result["business_rules"][:3]  # Limit to top 3
            response_parts.append(f"**Key Business Rules**:\n" + "\n".join([f"• {rule}" for rule in rules]))
        
        if "criticality_assessment" in analysis_result:
            response_parts.append(f"**Business Impact**: {analysis_result['criticality_assessment']}")
    
    # Field usage analysis
    elif analysis_type == "field_usage":
        if "field_usage_patterns" in analysis_result:
            patterns = analysis_result["field_usage_patterns"]
            if isinstance(patterns, dict):
                pattern_summary = []
                for field, usage in list(patterns.items())[:5]:  # Top 5 fields
                    pattern_summary.append(f"• {field}: {usage.get('usage_type', 'Unknown')} - {usage.get('description', 'No description')}")
                response_parts.append("**Field Usage Patterns**:\n" + "\n".join(pattern_summary))
        
        if "optimization_suggestions" in analysis_result and analysis_result["optimization_suggestions"]:
            suggestions = analysis_result["optimization_suggestions"][:3]
            response_parts.append("**Optimization Suggestions**:\n" + "\n".join([f"• {sug}" for sug in suggestions]))
    
    # Dependencies analysis
    elif analysis_type == "dependencies":
        if "dependency_network" in analysis_result:
            network = analysis_result["dependency_network"]
            if isinstance(network, dict):
                response_parts.append(f"**Dependencies Summary**: Found {network.get('total_dependencies', 0)} dependencies")
        
        if "missing_dependencies" in analysis_result and analysis_result["missing_dependencies"]:
            missing = analysis_result["missing_dependencies"][:3]
            response_parts.append("**Missing Dependencies**:\n" + "\n".join([f"• {dep}" for dep in missing]))
    
    # Modernization analysis
    elif analysis_type == "modernization":
        if "modernization_strategy" in analysis_result:
            response_parts.append(f"**Modernization Strategy**: {analysis_result['modernization_strategy']}")
        
        if "effort_estimation" in analysis_result:
            response_parts.append(f"**Effort Estimate**: {analysis_result['effort_estimation']}")
    
    # Add confidence score
    confidence = analysis_result.get("confidence", 85)
    response_parts.append(f"\n*Analysis confidence: {confidence}%*")
    
    if not response_parts:
        return "I've analyzed this component, but the results are still being processed. Please try asking a more specific question."
    
    return "\n\n".join(response_parts)

async def _generate_conversational_response(llm_client: LLMClient, chat_message: ChatMessage, context: Dict[str, Any]) -> str:
    """Generate conversational response for general questions."""
    system_prompt = """
You are a helpful assistant for a COBOL and mainframe code analysis system. 
You help users understand their legacy codebases, plan modernization, and analyze business logic.

Be conversational, helpful, and specific. Use the provided context to give relevant answers.
If you don't have enough information, suggest specific actions the user can take.
"""
    
    user_prompt = f"""
User Message: {chat_message.message}
Context Type: {chat_message.context_type}

System Context:
- Total Components: {context['system_context'].get('total_components', 0)}
- Analyzed Components: {context['system_context'].get('analyzed_components', 0)}
- Analysis Completion: {context['system_context'].get('analysis_completion', 0):.1f}%

Component Context: {context.get('component_context', 'None selected')}

Please provide a helpful response.
"""
    
    try:
        response = await llm_client.chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=512
        )
        return response.get("content", "I'm here to help with your code analysis. What would you like to know?")
    except Exception as e:
        logger.error(f"Error generating conversational response: {e}")
        return "I'm here to help with your code analysis. What would you like to know?"

def _generate_suggested_actions(analysis_result: Dict[str, Any], component: Component) -> List[str]:
    """Generate suggested actions based on analysis result."""
    actions = []
    
    analysis_type = analysis_result.get("analysis_type", "")
    
    if analysis_type == "business_logic":
        actions.extend([
            "Analyze field usage patterns",
            "Check component dependencies",
            "Generate modernization plan"
        ])
    elif analysis_type == "field_usage":
        actions.extend([
            "Analyze business logic",
            "Check data validation rules",
            "Export field matrix"
        ])
    elif analysis_type == "dependencies":
        actions.extend([
            "View dependency graph",
            "Check for missing components",
            "Analyze impact of changes"
        ])
    elif analysis_type == "modernization":
        actions.extend([
            "Review implementation plan",
            "Assess migration risks",
            "Estimate effort and timeline"
        ])
    
    # Always include general actions
    actions.extend([
        f"View {component.name} source code",
        "Ask about specific functionality",
        "Compare with similar components"
    ])
    
    return actions[:4]  # Limit to 4 actions

def _get_general_suggestions(context: Dict[str, Any]) -> List[str]:
    """Get general suggestions when no specific analysis is performed."""
    suggestions = [
        "Upload COBOL or JCL files to begin analysis",
        "Select a component to analyze",
        "View the system dashboard",
        "Ask about business logic patterns"
    ]
    
    if context.get("component_context"):
        component = context["component_context"]["component"]
        suggestions = [
            f"Analyze business purpose of {component['name']}",
            f"Check dependencies for {component['name']}",
            f"View field usage in {component['name']}",
            "Generate modernization recommendations"
        ]
    
    return suggestions

def _get_available_actions(component: Component, context_type: str) -> List[str]:
    """Get available actions for component and context."""
    actions = [
        "analyze_business_logic",
        "analyze_field_usage", 
        "analyze_dependencies",
        "generate_modernization_plan",
        "view_source_code",
        "export_analysis"
    ]
    
    if context_type == "modernization":
        actions.insert(0, "create_migration_plan")
    elif context_type == "dependencies":
        actions.insert(0, "view_dependency_graph")
    
    return actions

def _get_suggested_questions(component: Component, context_type: str) -> List[str]:
    """Get suggested questions for component and context."""
    base_questions = [
        f"What is the business purpose of {component.name}?",
        f"How complex is {component.name}?",
        f"What are the main dependencies of {component.name}?",
        f"Show me the field usage in {component.name}"
    ]
    
    if context_type == "modernization":
        base_questions.extend([
            f"How can I modernize {component.name}?",
            f"What would be the effort to migrate {component.name}?"
        ])
    elif context_type == "dependencies":
        base_questions.extend([
            f"What components depend on {component.name}?",
            f"Are there any missing dependencies?"
        ])
    
    return base_questions[:6]  # Limit to 6 questions