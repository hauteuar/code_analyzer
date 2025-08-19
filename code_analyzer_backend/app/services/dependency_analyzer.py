import logging
from typing import Dict, List, Any, Optional, Set
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.models.component import Component, Dependency

logger = logging.getLogger(__name__)

class DependencyAnalyzer:
    """Analyze component dependencies with MCP integration."""
    
    def __init__(self, db: Session):
        self.db = db
        
    async def analyze_dependencies_mcp(self, component_id: int, depth: int = 2) -> Dict[str, Any]:
        """Analyze dependencies with MCP context and specified depth."""
        try:
            component = self.db.query(Component).filter(Component.id == component_id).first()
            if not component:
                raise ValueError(f"Component {component_id} not found")
            
            # Build dependency network
            network = await self._build_dependency_network(component, depth)
            
            # Analyze dependency health
            health_analysis = await self._analyze_dependency_health(network)
            
            # Identify critical paths
            critical_paths = await self._identify_critical_paths(network)
            
            # Find missing dependencies
            missing_deps = await self._find_missing_dependencies(component)
            
            # Calculate impact analysis
            impact_analysis = await self._calculate_impact_analysis(component, network)
            
            return {
                "component_name": component.name,
                "dependency_network": network,
                "health_analysis": health_analysis,
                "critical_paths": critical_paths,
                "missing_dependencies": missing_deps,
                "impact_analysis": impact_analysis,
                "recommendations": await self._generate_dependency_recommendations(network, health_analysis)
            }
            
        except Exception as e:
            logger.error(f"Dependency analysis failed: {e}")
            return {
                "error": str(e),
                "component_id": component_id
            }
    
    async def _build_dependency_network(self, root_component: Component, depth: int) -> Dict[str, Any]:
        """Build complete dependency network with specified depth."""
        network = {
            "root_component": {
                "id": root_component.id,
                "name": root_component.name,
                "type": root_component.type
            },
            "dependencies": {
                "outgoing": [],  # Components this one depends on
                "incoming": [],  # Components that depend on this one
                "levels": {}     # Dependencies by level/depth
            },
            "total_dependencies": 0,
            "max_depth_reached": 0
        }
        
        visited = set()
        
        # Build outgoing dependencies (what this component uses)
        await self._build_outgoing_dependencies(root_component, network, visited, depth, 0)
        
        # Build incoming dependencies (what uses this component)
        visited.clear()
        await self._build_incoming_dependencies(root_component, network, visited, depth, 0)
        
        network["total_dependencies"] = len(network["dependencies"]["outgoing"]) + len(network["dependencies"]["incoming"])
        
        return network
    
    async def _build_outgoing_dependencies(self, component: Component, network: Dict[str, Any], visited: Set[int], max_depth: int, current_depth: int):
        """Build outgoing dependency tree."""
        if current_depth >= max_depth or component.id in visited:
            return
        
        visited.add(component.id)
        network["max_depth_reached"] = max(network["max_depth_reached"], current_depth)
        
        # Get direct dependencies
        outgoing_deps = self.db.query(Dependency).filter(
            Dependency.from_component_id == component.id
        ).all()
        
        level_deps = []
        
        for dep in outgoing_deps:
            dep_info = {
                "dependency_id": dep.id,
                "type": dep.dependency_type,
                "reference_name": dep.reference_name,
                "is_missing": dep.is_missing,
                "line_number": dep.line_number,
                "context": dep.context,
                "depth": current_depth + 1
            }
            
            if dep.to_component_id:
                target_component = self.db.query(Component).filter(Component.id == dep.to_component_id).first()
                if target_component:
                    dep_info["target_component"] = {
                        "id": target_component.id,
                        "name": target_component.name,
                        "type": target_component.type,
                        "status": target_component.status
                    }
                    
                    # Recursively analyze next level
                    if current_depth + 1 < max_depth:
                        await self._build_outgoing_dependencies(target_component, network, visited, max_depth, current_depth + 1)
            
            level_deps.append(dep_info)
        
        if level_deps:
            if str(current_depth + 1) not in network["dependencies"]["levels"]:
                network["dependencies"]["levels"][str(current_depth + 1)] = {"outgoing": [], "incoming": []}
            network["dependencies"]["levels"][str(current_depth + 1)]["outgoing"].extend(level_deps)
        
        network["dependencies"]["outgoing"].extend(level_deps)
    
    async def _build_incoming_dependencies(self, component: Component, network: Dict[str, Any], visited: Set[int], max_depth: int, current_depth: int):
        """Build incoming dependency tree."""
        if current_depth >= max_depth or component.id in visited:
            return
        
        visited.add(component.id)
        
        # Get components that depend on this one
        incoming_deps = self.db.query(Dependency).filter(
            Dependency.to_component_id == component.id
        ).all()
        
        level_deps = []
        
        for dep in incoming_deps:
            dep_info = {
                "dependency_id": dep.id,
                "type": dep.dependency_type,
                "reference_name": dep.reference_name,
                "line_number": dep.line_number,
                "context": dep.context,
                "depth": current_depth + 1
            }
            
            if dep.from_component_id:
                source_component = self.db.query(Component).filter(Component.id == dep.from_component_id).first()
                if source_component:
                    dep_info["source_component"] = {
                        "id": source_component.id,
                        "name": source_component.name,
                        "type": source_component.type,
                        "status": source_component.status
                    }
                    
                    # Recursively analyze next level
                    if current_depth + 1 < max_depth:
                        await self._build_incoming_dependencies(source_component, network, visited, max_depth, current_depth + 1)
            
            level_deps.append(dep_info)
        
        if level_deps:
            if str(current_depth + 1) not in network["dependencies"]["levels"]:
                network["dependencies"]["levels"][str(current_depth + 1)] = {"outgoing": [], "incoming": []}
            network["dependencies"]["levels"][str(current_depth + 1)]["incoming"].extend(level_deps)
        
        network["dependencies"]["incoming"].extend(level_deps)
    
    async def _analyze_dependency_health(self, network: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze the health of the dependency network."""
        health = {
            "overall_score": 0,
            "issues": [],
            "strengths": [],
            "metrics": {
                "missing_dependencies": 0,
                "circular_dependencies": 0,
                "deep_dependency_chains": 0,
                "healthy_dependencies": 0
            }
        }
        
        total_deps = network["total_dependencies"]
        if total_deps == 0:
            health["overall_score"] = 100
            health["strengths"].append("No external dependencies - self-contained component")
            return health
        
        # Count missing dependencies
        for dep in network["dependencies"]["outgoing"]:
            if dep.get("is_missing", False):
                health["metrics"]["missing_dependencies"] += 1
                health["issues"].append(f"Missing dependency: {dep['reference_name']}")
        
        # Check for deep dependency chains
        max_depth = network.get("max_depth_reached", 0)
        if max_depth > 3:
            health["metrics"]["deep_dependency_chains"] = 1
            health["issues"].append(f"Deep dependency chain detected (depth: {max_depth})")
        
        # Check for circular dependencies (simplified check)
        if await self._detect_circular_dependencies(network):
            health["metrics"]["circular_dependencies"] = 1
            health["issues"].append("Potential circular dependency detected")
        
        # Calculate healthy dependencies
        health["metrics"]["healthy_dependencies"] = total_deps - health["metrics"]["missing_dependencies"]
        
        # Calculate overall score
        issue_penalty = (
            health["metrics"]["missing_dependencies"] * 10 +
            health["metrics"]["circular_dependencies"] * 20 +
            health["metrics"]["deep_dependency_chains"] * 5
        )
        
        health["overall_score"] = max(0, 100 - issue_penalty)
        
        # Add strengths
        if health["metrics"]["healthy_dependencies"] > 0:
            health["strengths"].append(f"{health['metrics']['healthy_dependencies']} healthy dependencies")
        
        if health["metrics"]["missing_dependencies"] == 0:
            health["strengths"].append("No missing dependencies")
        
        return health
    
    async def _detect_circular_dependencies(self, network: Dict[str, Any]) -> bool:
        """Detect potential circular dependencies (simplified)."""
        # This is a simplified check - in a full implementation, you'd need
        # a more sophisticated graph traversal algorithm
        root_name = network["root_component"]["name"]
        
        for dep in network["dependencies"]["outgoing"]:
            target_comp = dep.get("target_component", {})
            if target_comp.get("name") == root_name:
                return True
        
        return False
    
    async def _identify_critical_paths(self, network: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Identify critical dependency paths."""
        critical_paths = []
        
        # Find longest dependency chains
        for level_str, level_data in network["dependencies"]["levels"].items():
            level = int(level_str)
            if level >= 2:  # Consider paths of depth 2+ as potentially critical
                for dep in level_data["outgoing"]:
                    if not dep.get("is_missing", False):
                        critical_paths.append({
                            "depth": level,
                            "dependency_type": dep["type"],
                            "target": dep.get("target_component", {}).get("name", dep["reference_name"]),
                            "criticality": "high" if level >= 3 else "medium"
                        })
        
        # Sort by depth (deepest first)
        critical_paths.sort(key=lambda x: x["depth"], reverse=True)
        
        return critical_paths[:10]  # Return top 10 critical paths
    
    async def _find_missing_dependencies(self, component: Component) -> List[Dict[str, Any]]:
        """Find missing dependencies for component."""
        missing_deps = self.db.query(Dependency).filter(
            and_(
                Dependency.from_component_id == component.id,
                Dependency.is_missing == True
            )
        ).all()
        
        return [
            {
                "reference_name": dep.reference_name,
                "dependency_type": dep.dependency_type,
                "line_number": dep.line_number,
                "context": dep.context,
                "impact": "high" if dep.dependency_type in ["CALL", "COPY"] else "medium"
            }
            for dep in missing_deps
        ]
    
    async def _calculate_impact_analysis(self, component: Component, network: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate impact analysis for component changes."""
        impact = {
            "affected_components": [],
            "risk_level": "low",
            "recommendations": []
        }
        affected_set = set()
        for dep in network["dependencies"]["incoming"]:
            source_comp = dep.get("source_component", {})       
            if source_comp:
                affected_set.add((source_comp["id"], source_comp["name"], source_comp["type"]))
                impact["affected_components"].append({
                    "id": source_comp["id"],
                    "name": source_comp["name"],
                    "type": source_comp["type"]
                })

        num_affected = len(impact["affected_components"])
        if num_affected > 20:
            impact["risk_level"] = "high"
        elif num_affected > 5:
            impact["risk_level"] = "medium"
        else:
            impact["risk_level"] = "low"    

        if impact["risk_level"] in ["medium", "high"]:
            impact["recommendations"].append("Conduct thorough testing of affected components.")
            impact["recommendations"].append("Notify stakeholders of potential impacts.")   
        if network["max_depth_reached"] > 3:
            impact["recommendations"].append("Review deep dependency chains for potential simplification.") 
            