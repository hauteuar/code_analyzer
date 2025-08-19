import asyncio
import json
import logging
from typing import Dict, List, Any, Optional, Union
from dataclasses import dataclass, asdict
from enum import Enum
import aiohttp
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.models.component import Component, Field, Dependency, Analysis, ChatHistory
from app.services.context_builder import ContextBuilder
from app.utils.llm_client import LLMClient

logger = logging.getLogger(__name__)

class MCPMessageType(Enum):
    """MCP Message types."""
    INITIALIZE = "initialize"
    LIST_TOOLS = "list_tools"
    CALL_TOOL = "call_tool"
    LIST_RESOURCES = "list_resources"
    READ_RESOURCE = "read_resource"
    SUBSCRIBE = "subscribe"
    NOTIFICATION = "notification"

@dataclass
class MCPMessage:
    """MCP Protocol Message."""
    jsonrpc: str = "2.0"
    id: Optional[Union[str, int]] = None
    method: Optional[str] = None
    params: Optional[Dict[str, Any]] = None
    result: Optional[Any] = None
    error: Optional[Dict[str, Any]] = None

@dataclass
class MCPTool:
    """MCP Tool definition."""
    name: str
    description: str
    inputSchema: Dict[str, Any]

@dataclass
class MCPResource:
    """MCP Resource definition."""
    uri: str
    name: str
    description: Optional[str] = None
    mimeType: Optional[str] = None

class MCPAgent:
    """Model Context Protocol Agent for Enhanced Code Analysis."""
    
    def __init__(self):
        self.tools = {}
        self.resources = {}
        self.context_builder = ContextBuilder()
        self.llm_client = LLMClient()
        self.session_contexts = {}
        self.is_initialized = False
        
    async def initialize(self):
        """Initialize MCP Agent with tools and resources."""
        await self._register_tools()
        await self._register_resources()
        self.is_initialized = True
        logger.info("MCP Agent initialized with tools and resources")
        
    async def _register_tools(self):
        """Register available tools for the MCP agent."""
        self.tools = {
            "analyze_component": MCPTool(
                name="analyze_component",
                description="Analyze a specific component for business logic, complexity, and modernization opportunities",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "component_id": {"type": "integer", "description": "Component ID to analyze"},
                        "analysis_type": {"type": "string", "enum": ["business_logic", "complexity", "modernization", "dependencies"], "description": "Type of analysis to perform"}
                    },
                    "required": ["component_id", "analysis_type"]
                }
            ),
            "extract_field_usage": MCPTool(
                name="extract_field_usage",
                description="Extract and analyze field usage patterns across components",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "component_id": {"type": "integer", "description": "Component ID to analyze"},
                        "field_name": {"type": "string", "description": "Specific field name (optional)"}
                    },
                    "required": ["component_id"]
                }
            ),
            "analyze_dependencies": MCPTool(
                name="analyze_dependencies",
                description="Analyze component dependencies and identify missing or problematic relationships",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "component_id": {"type": "integer", "description": "Component ID to analyze"},
                        "depth": {"type": "integer", "default": 2, "description": "Dependency analysis depth"}
                    },
                    "required": ["component_id"]
                }
            ),
            "generate_modernization_plan": MCPTool(
                name="generate_modernization_plan",
                description="Generate a modernization plan for legacy components",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "component_ids": {"type": "array", "items": {"type": "integer"}, "description": "List of component IDs"},
                        "target_platform": {"type": "string", "enum": ["java", "dotnet", "python", "microservices"], "description": "Target modernization platform"}
                    },
                    "required": ["component_ids", "target_platform"]
                }
            ),
            "search_components": MCPTool(
                name="search_components",
                description="Search and filter components based on various criteria",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query"},
                        "component_type": {"type": "string", "description": "Filter by component type"},
                        "business_area": {"type": "string", "description": "Filter by business area"}
                    },
                    "required": ["query"]
                }
            ),
            "calculate_metrics": MCPTool(
                name="calculate_metrics",
                description="Calculate various code metrics and quality indicators",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "metric_type": {"type": "string", "enum": ["complexity", "maintainability", "testability", "coupling"], "description": "Type of metric to calculate"},
                        "scope": {"type": "string", "enum": ["component", "system", "module"], "description": "Scope of analysis"}
                    },
                    "required": ["metric_type", "scope"]
                }
            )
        }
        
    async def _register_resources(self):
        """Register available resources for the MCP agent."""
        self.resources = {
            "component_source": MCPResource(
                uri="cobol://components/{component_id}/source",
                name="Component Source Code",
                description="Access to original source code of components",
                mimeType="text/plain"
            ),
            "component_analysis": MCPResource(
                uri="analysis://components/{component_id}/analysis",
                name="Component Analysis Results",
                description="Detailed analysis results for components",
                mimeType="application/json"
            ),
            "dependency_graph": MCPResource(
                uri="graph://dependencies/{component_id}",
                name="Dependency Graph",
                description="Visual dependency graph data",
                mimeType="application/json"
            ),
            "field_matrix": MCPResource(
                uri="matrix://fields/{component_id}",
                name="Field Usage Matrix",
                description="Field usage analysis matrix",
                mimeType="application/json"
            ),
            "business_rules": MCPResource(
                uri="rules://components/{component_id}/business",
                name="Business Rules",
                description="Extracted business rules and logic",
                mimeType="application/json"
            )
        }
    
    async def process_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Process incoming MCP message."""
        try:
            mcp_msg = MCPMessage(**message)
            
            if mcp_msg.method == MCPMessageType.INITIALIZE.value:
                return await self._handle_initialize(mcp_msg)
            elif mcp_msg.method == MCPMessageType.LIST_TOOLS.value:
                return await self._handle_list_tools(mcp_msg)
            elif mcp_msg.method == MCPMessageType.CALL_TOOL.value:
                return await self._handle_call_tool(mcp_msg)
            elif mcp_msg.method == MCPMessageType.LIST_RESOURCES.value:
                return await self._handle_list_resources(mcp_msg)
            elif mcp_msg.method == MCPMessageType.READ_RESOURCE.value:
                return await self._handle_read_resource(mcp_msg)
            else:
                return self._create_error_response(mcp_msg.id, "Method not found", -32601)
                
        except Exception as e:
            logger.error(f"Error processing MCP message: {e}")
            return self._create_error_response(None, str(e), -32603)
    
    async def _handle_initialize(self, message: MCPMessage) -> Dict[str, Any]:
        """Handle MCP initialization."""
        return {
            "jsonrpc": "2.0",
            "id": message.id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {"listChanged": True},
                    "resources": {"subscribe": True, "listChanged": True},
                    "logging": {}
                },
                "serverInfo": {
                    "name": "Enhanced Code Analyzer",
                    "version": "2.0.0"
                }
            }
        }
    
    async def _handle_list_tools(self, message: MCPMessage) -> Dict[str, Any]:
        """Handle list tools request."""
        tools_list = [asdict(tool) for tool in self.tools.values()]
        return {
            "jsonrpc": "2.0",
            "id": message.id,
            "result": {"tools": tools_list}
        }
    
    async def _handle_call_tool(self, message: MCPMessage) -> Dict[str, Any]:
        """Handle tool call request."""
        tool_name = message.params.get("name")
        arguments = message.params.get("arguments", {})
        
        if tool_name not in self.tools:
            return self._create_error_response(message.id, f"Tool '{tool_name}' not found", -32602)
        
        try:
            result = await self._execute_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": message.id,
                "result": {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]}
            }
        except Exception as e:
            return self._create_error_response(message.id, f"Tool execution failed: {str(e)}", -32603)
    
    async def _handle_list_resources(self, message: MCPMessage) -> Dict[str, Any]:
        """Handle list resources request."""
        resources_list = [asdict(resource) for resource in self.resources.values()]
        return {
            "jsonrpc": "2.0",
            "id": message.id,
            "result": {"resources": resources_list}
        }
    
    async def _handle_read_resource(self, message: MCPMessage) -> Dict[str, Any]:
        """Handle read resource request."""
        uri = message.params.get("uri")
        
        try:
            content = await self._read_resource_content(uri)
            return {
                "jsonrpc": "2.0",
                "id": message.id,
                "result": {"contents": [content]}
            }
        except Exception as e:
            return self._create_error_response(message.id, f"Resource read failed: {str(e)}", -32603)
    
    async def _execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a specific tool with given arguments."""
        db = SessionLocal()
        try:
            if tool_name == "analyze_component":
                return await self._analyze_component_tool(db, arguments)
            elif tool_name == "extract_field_usage":
                return await self._extract_field_usage_tool(db, arguments)
            elif tool_name == "analyze_dependencies":
                return await self._analyze_dependencies_tool(db, arguments)
            elif tool_name == "generate_modernization_plan":
                return await self._generate_modernization_plan_tool(db, arguments)
            elif tool_name == "search_components":
                return await self._search_components_tool(db, arguments)
            elif tool_name == "calculate_metrics":
                return await self._calculate_metrics_tool(db, arguments)
            else:
                raise ValueError(f"Unknown tool: {tool_name}")
        finally:
            db.close()
    
    async def _analyze_component_tool(self, db: Session, args: Dict[str, Any]) -> Dict[str, Any]:
        """Tool: Analyze component with MCP context."""
        component_id = args["component_id"]
        analysis_type = args["analysis_type"]
        
        component = db.query(Component).filter(Component.id == component_id).first()
        if not component:
            raise ValueError(f"Component {component_id} not found")
        
        # Build rich context using MCP
        context = await self.context_builder.build_component_context(db, component, analysis_type)
        
        # Perform agentic analysis
        from app.services.agentic_analyzer import AgenticAnalyzer
        analyzer = AgenticAnalyzer(db, self.llm_client)
        result = await analyzer.analyze_with_context(component, context, analysis_type)
        
        # Store analysis result
        analysis = Analysis(
            component_id=component_id,
            analysis_type=analysis_type,
            result=result,
            confidence_score=result.get("confidence", 85),
            llm_model="mcp_agent",
            tokens_used=result.get("tokens_used", 0)
        )
        db.add(analysis)
        db.commit()
        
        return result
    
    async def _extract_field_usage_tool(self, db: Session, args: Dict[str, Any]) -> Dict[str, Any]:
        """Tool: Extract field usage patterns."""
        component_id = args["component_id"]
        field_name = args.get("field_name")
        
        component = db.query(Component).filter(Component.id == component_id).first()
        if not component:
            raise ValueError(f"Component {component_id} not found")
        
        fields_query = db.query(Field).filter(Field.component_id == component_id)
        if field_name:
            fields_query = fields_query.filter(Field.name == field_name)
        
        fields = fields_query.all()
        
        # Analyze field usage with MCP context
        from app.services.field_analyzer import FieldAnalyzer
        analyzer = FieldAnalyzer(db)
        
        usage_analysis = {}
        for field in fields:
            usage_data = await analyzer.analyze_field_usage_mcp(component, field)
            usage_analysis[field.name] = usage_data
        
        return {
            "component_name": component.name,
            "total_fields": len(fields),
            "field_usage_analysis": usage_analysis,
            "summary": analyzer.generate_usage_summary(usage_analysis)
        }
    
    async def _analyze_dependencies_tool(self, db: Session, args: Dict[str, Any]) -> Dict[str, Any]:
        """Tool: Analyze component dependencies."""
        component_id = args["component_id"]
        depth = args.get("depth", 2)
        
        from app.services.dependency_analyzer import DependencyAnalyzer
        analyzer = DependencyAnalyzer(db)
        
        result = await analyzer.analyze_dependencies_mcp(component_id, depth)
        return result
    
    async def _generate_modernization_plan_tool(self, db: Session, args: Dict[str, Any]) -> Dict[str, Any]:
        """Tool: Generate modernization plan."""
        component_ids = args["component_ids"]
        target_platform = args["target_platform"]
        
        from app.services.modernization_planner import ModernizationPlanner
        planner = ModernizationPlanner(db, self.llm_client)
        
        plan = await planner.generate_plan_mcp(component_ids, target_platform)
        return plan
    
    async def _search_components_tool(self, db: Session, args: Dict[str, Any]) -> Dict[str, Any]:
        """Tool: Search components."""
        query = args["query"]
        component_type = args.get("component_type")
        business_area = args.get("business_area")
        
        from app.services.component_search import ComponentSearch
        search = ComponentSearch(db)
        
        results = await search.search_mcp(query, component_type, business_area)
        return results
    
    async def _calculate_metrics_tool(self, db: Session, args: Dict[str, Any]) -> Dict[str, Any]:
        """Tool: Calculate code metrics."""
        metric_type = args["metric_type"]
        scope = args["scope"]
        
        from app.services.metrics_calculator import MetricsCalculator
        calculator = MetricsCalculator(db)
        
        metrics = await calculator.calculate_mcp(metric_type, scope)
        return metrics
    
    async def _read_resource_content(self, uri: str) -> Dict[str, Any]:
        """Read resource content by URI."""
        # Parse URI to determine resource type and parameters
        if uri.startswith("cobol://components/"):
            component_id = uri.split("/")[2]
            return await self._read_component_source(int(component_id))
        elif uri.startswith("analysis://components/"):
            component_id = uri.split("/")[2]
            return await self._read_component_analysis(int(component_id))
        elif uri.startswith("graph://dependencies/"):
            component_id = uri.split("/")[2]
            return await self._read_dependency_graph(int(component_id))
        elif uri.startswith("matrix://fields/"):
            component_id = uri.split("/")[2]
            return await self._read_field_matrix(int(component_id))
        elif uri.startswith("rules://components/"):
            component_id = uri.split("/")[2]
            return await self._read_business_rules(int(component_id))
        else:
            raise ValueError(f"Unknown resource URI: {uri}")
    
    async def _read_component_source(self, component_id: int) -> Dict[str, Any]:
        """Read component source code."""
        db = SessionLocal()
        try:
            component = db.query(Component).filter(Component.id == component_id).first()
            if not component or not component.file_path:
                raise ValueError(f"Component {component_id} source not found")
            
            with open(component.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                source_code = f.read()
            
            return {
                "type": "text",
                "text": source_code,
                "mimeType": "text/plain"
            }
        finally:
            db.close()
    
    async def _read_component_analysis(self, component_id: int) -> Dict[str, Any]:
        """Read component analysis results."""
        db = SessionLocal()
        try:
            analyses = db.query(Analysis).filter(Analysis.component_id == component_id).all()
            analysis_data = [
                {
                    "type": analysis.analysis_type,
                    "result": analysis.result,
                    "confidence": analysis.confidence_score,
                    "created_at": analysis.created_at.isoformat() if analysis.created_at else None
                }
                for analysis in analyses
            ]
            
            return {
                "type": "text",
                "text": json.dumps(analysis_data, indent=2),
                "mimeType": "application/json"
            }
        finally:
            db.close()
    
    def _create_error_response(self, request_id: Any, message: str, code: int) -> Dict[str, Any]:
        """Create MCP error response."""
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": code,
                "message": message
            }
        }

# Global MCP agent instance
mcp_agent = MCPAgent()
