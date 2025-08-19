# app/services/agentic_analyzer.py
import asyncio
import json
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from enum import Enum

from app.models.component import Component, Field, Dependency, Analysis
from app.utils.llm_client import LLMClient
from app.services.context_builder import ContextBuilder

logger = logging.getLogger(__name__)

class AnalysisMode(Enum):
    """Analysis modes for agentic analyzer."""
    EXPLORATORY = "exploratory"
    FOCUSED = "focused"
    COMPREHENSIVE = "comprehensive"
    INTERACTIVE = "interactive"

@dataclass
class AnalysisContext:
    """Context for agentic analysis."""
    component: Component
    source_code: str
    fields: List[Field]
    dependencies: List[Dependency]
    related_components: List[Component]
    business_domain: str
    analysis_history: List[Analysis]
    user_intent: str
    conversation_context: List[Dict[str, str]]

class AgenticAnalyzer:
    """Agentic analyzer using MCP for intelligent code analysis."""
    
    def __init__(self, db, llm_client: LLMClient):
        self.db = db
        self.llm_client = llm_client
        self.context_builder = ContextBuilder()
        self.analysis_templates = self._load_analysis_templates()
        
    def _load_analysis_templates(self) -> Dict[str, str]:
        """Load analysis prompt templates."""
        return {
            "business_logic": """
You are an expert COBOL business analyst. Analyze the following component for business logic patterns:

COMPONENT: {component_name}
TYPE: {component_type}
SOURCE CODE:
{source_code}

FIELDS:
{fields_context}

DEPENDENCIES:
{dependencies_context}

ANALYSIS INSTRUCTIONS:
1. Identify the core business purpose and functionality
2. Extract business rules and logic patterns
3. Identify data validation and processing rules
4. Determine input/output patterns
5. Assess business criticality and impact
6. Identify potential modernization opportunities
7. Suggest business-friendly names and descriptions

Provide a detailed analysis in JSON format with:
- business_purpose: Clear business description
- business_rules: List of identified business rules
- data_processing: Input/output data flow description
- validation_logic: Data validation rules
- criticality_assessment: Business impact assessment
- modernization_opportunities: Specific recommendations
- confidence: Confidence score (0-100)
""",
            
            "field_usage": """
You are an expert COBOL data analyst. Analyze field usage patterns in the following component:

COMPONENT: {component_name}
FIELDS TO ANALYZE:
{fields_context}

SOURCE CODE:
{source_code}

DEPENDENCIES:
{dependencies_context}

ANALYSIS INSTRUCTIONS:
1. Identify how each field is used (INPUT/OUTPUT/PROCESSING/REFERENCE)
2. Determine data flow patterns
3. Identify field relationships and hierarchies
4. Assess data validation patterns
5. Identify unused or redundant fields
6. Analyze field naming conventions
7. Suggest optimization opportunities

Provide detailed field usage analysis in JSON format with:
- field_usage_patterns: Detailed usage for each field
- data_flow_analysis: How data moves through the program
- validation_patterns: Field validation logic
- optimization_suggestions: Recommendations for improvement
- field_relationships: Dependencies between fields
- confidence: Confidence score (0-100)
""",
            
            "dependencies": """
You are an expert in COBOL system architecture. Analyze the dependency relationships:

COMPONENT: {component_name}
TYPE: {component_type}

DEPENDENCIES FROM THIS COMPONENT:
{dependencies_from}

DEPENDENCIES TO THIS COMPONENT:
{dependencies_to}

RELATED COMPONENTS:
{related_components}

ANALYSIS INSTRUCTIONS:
1. Map the complete dependency network
2. Identify critical dependency paths
3. Assess dependency health and risks
4. Identify circular dependencies
5. Assess modernization impact on dependencies
6. Identify missing or broken dependencies
7. Suggest dependency optimization strategies

Provide dependency analysis in JSON format with:
- dependency_network: Complete mapping of relationships
- critical_paths: Most important dependency chains
- risk_assessment: Potential issues and risks
- missing_dependencies: Identified gaps
- optimization_strategies: Recommendations
- impact_analysis: Change impact assessment
- confidence: Confidence score (0-100)
""",
            
            "modernization": """
You are a legacy modernization expert. Analyze this component for modernization:

COMPONENT: {component_name}
TYPE: {component_type}
BUSINESS CONTEXT: {business_context}

SOURCE CODE:
{source_code}

CURRENT ANALYSIS:
{existing_analysis}

TARGET PLATFORM: {target_platform}

MODERNIZATION INSTRUCTIONS:
1. Assess modernization readiness and complexity
2. Identify modernization patterns and strategies
3. Suggest target architecture and technologies
4. Estimate effort and risk
5. Provide step-by-step modernization plan
6. Identify potential blockers and challenges
7. Suggest testing and validation strategies

Provide modernization plan in JSON format with:
- readiness_assessment: Current state analysis
- modernization_strategy: Recommended approach
- target_architecture: Proposed new design
- implementation_plan: Step-by-step plan
- effort_estimation: Time and resource estimates
- risk_analysis: Potential challenges and mitigations
- testing_strategy: Validation approach
- confidence: Confidence score (0-100)
"""
        }
    
    async def analyze_with_context(self, component: Component, context: AnalysisContext, analysis_type: str) -> Dict[str, Any]:
        """Perform agentic analysis with rich context."""
        try:
            # Select appropriate analysis template
            template = self.analysis_templates.get(analysis_type, self.analysis_templates["business_logic"])
            
            # Build context-aware prompt
            prompt = await self._build_analysis_prompt(template, context, analysis_type)
            
            # Perform LLM analysis with agentic reasoning
            result = await self._perform_agentic_analysis(prompt, analysis_type, context)
            
            # Post-process and validate results
            validated_result = await self._validate_and_enhance_result(result, context)
            
            return validated_result
            
        except Exception as e:
            logger.error(f"Agentic analysis failed: {e}")
            return {
                "error": str(e),
                "analysis_type": analysis_type,
                "component_name": component.name,
                "confidence": 0
            }
    
    async def _build_analysis_prompt(self, template: str, context: AnalysisContext, analysis_type: str) -> str:
        """Build context-aware analysis prompt."""
        # Format source code for analysis
        source_code = context.source_code[:4000]  # Limit for token management
        
        # Format fields context
        fields_context = "\n".join([
            f"- {field.name} ({field.level}): {field.pic_clause or 'No PIC'} - {field.business_purpose or 'Purpose TBD'}"
            for field in context.fields[:20]  # Limit fields
        ])
        
        # Format dependencies context
        deps_from = "\n".join([
            f"- {dep.dependency_type}: {dep.reference_name} (Line {dep.line_number})"
            for dep in context.dependencies if not dep.is_missing
        ][:10])
        
        deps_to = "\n".join([
            f"- Referenced by: {dep.from_component.name if dep.from_component else 'Unknown'}"
            for dep in context.dependencies
        ][:10])
        
        # Format related components
        related_context = "\n".join([
            f"- {comp.name} ({comp.type}): {comp.business_purpose or 'No description'}"
            for comp in context.related_components[:5]
        ])
        
        # Build conversation context
        conversation_summary = ""
        if context.conversation_context:
            recent_messages = context.conversation_context[-3:]  # Last 3 messages
            conversation_summary = "CONVERSATION CONTEXT:\n" + "\n".join([
                f"{msg['sender']}: {msg['message']}" for msg in recent_messages
            ])
        
        # Format the prompt with all context
        formatted_prompt = template.format(
            component_name=context.component.name,
            component_type=context.component.type,
            source_code=source_code,
            fields_context=fields_context,
            dependencies_context=f"FROM:\n{deps_from}\n\nTO:\n{deps_to}",
            dependencies_from=deps_from,
            dependencies_to=deps_to,
            related_components=related_context,
            business_context=context.business_domain,
            existing_analysis=json.dumps([a.result for a in context.analysis_history[-2:]], indent=2),
            target_platform="microservices",  # Default target
            conversation_context=conversation_summary
        )
        
        return formatted_prompt
    
    async def _perform_agentic_analysis(self, prompt: str, analysis_type: str, context: AnalysisContext) -> Dict[str, Any]:
        """Perform analysis using agentic reasoning with LLM."""
        try:
            # Create agentic system prompt
            system_prompt = f"""
You are an intelligent code analysis agent specializing in COBOL and mainframe systems. 
You have deep expertise in business logic analysis, modernization planning, and system architecture.

Current Analysis Mode: {analysis_type}
User Intent: {context.user_intent}

Instructions:
1. Think step-by-step through the analysis
2. Consider multiple perspectives and approaches
3. Provide actionable insights and recommendations
4. Always include confidence scores for your assessments
5. Structure your response as valid JSON
6. Be specific and detailed in your analysis
7. Consider business impact and technical feasibility

Maintain context from previous analyses and conversations.
"""
            
            # Call LLM with agentic reasoning
            response = await self.llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,  # Lower temperature for consistent analysis
                max_tokens=2048
            )
            
            # Parse JSON response
            analysis_text = response.get("content", "{}")
            try:
                result = json.loads(analysis_text)
            except json.JSONDecodeError:
                # Fallback: extract JSON from text
                result = self._extract_json_from_text(analysis_text)
            
            # Add metadata
            result["analysis_type"] = analysis_type
            result["component_id"] = context.component.id
            result["tokens_used"] = response.get("usage", {}).get("total_tokens", 0)
            result["timestamp"] = asyncio.get_event_loop().time()
            
            return result
            
        except Exception as e:
            logger.error(f"LLM analysis failed: {e}")
            return {
                "error": f"Analysis failed: {str(e)}",
                "analysis_type": analysis_type,
                "confidence": 0
            }
    
    async def _validate_and_enhance_result(self, result: Dict[str, Any], context: AnalysisContext) -> Dict[str, Any]:
        """Validate and enhance analysis results."""
        # Ensure required fields
        if "confidence" not in result:
            result["confidence"] = 75  # Default confidence
        
        # Validate confidence score
        if not isinstance(result.get("confidence"), (int, float)):
            result["confidence"] = 75
        else:
            result["confidence"] = max(0, min(100, result["confidence"]))
        
        # Add component context
        result["component_name"] = context.component.name
        result["component_type"] = context.component.type
        
        # Add enhancement metadata
        result["enhanced_at"] = asyncio.get_event_loop().time()
        result["context_fields_count"] = len(context.fields)
        result["context_dependencies_count"] = len(context.dependencies)
        
        return result
    
    def _extract_json_from_text(self, text: str) -> Dict[str, Any]:
        """Extract JSON from text response."""
        try:
            # Find JSON block in text
            start = text.find("{")
            end = text.rfind("}") + 1
            if start != -1 and end != 0:
                json_text = text[start:end]
                return json.loads(json_text)
        except:
            pass
        
        # Fallback response
        return {
            "analysis_result": text,
            "confidence": 50,
            "format_error": "Could not parse JSON response"
        }
