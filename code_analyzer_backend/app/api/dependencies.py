# app/api/dependencies.py
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional

from app.database.connection import get_db
from app.services.dependency_analyzer import DependencyAnalyzer
from app.models.component import Component, Dependency

router = APIRouter()

class DependencyAnalysisRequest(BaseModel):
    component_id: int
    depth: int = 2
    include_missing: bool = True

@router.get("/component/{component_id}")
async def get_component_dependencies(
    component_id: int,
    depth: int = Query(1, ge=1, le=5),
    include_missing: bool = Query(True),
    db: Session = Depends(get_db)
):
    """Get dependencies for a specific component."""
    component = db.query(Component).filter(Component.id == component_id).first()
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")
    
    try:
        analyzer = DependencyAnalyzer(db)
        result = await analyzer.analyze_dependencies_mcp(component_id, depth)
        
        if not include_missing:
            # Filter out missing dependencies
            result["dependency_network"]["dependencies"]["outgoing"] = [
                dep for dep in result["dependency_network"]["dependencies"]["outgoing"]
                if not dep.get("is_missing", False)
            ]
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Dependency analysis failed: {str(e)}")

@router.post("/analyze")
async def analyze_dependencies(
    request: DependencyAnalysisRequest,
    db: Session = Depends(get_db)
):
    """Analyze component dependencies with MCP integration."""
    try:
        from app.services.mcp_agent import mcp_agent
        
        result = await mcp_agent._execute_tool("analyze_dependencies", {
            "component_id": request.component_id,
            "depth": request.depth
        })
        
        return {
            'status': 'success',
            'analysis': result
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Dependency analysis failed: {str(e)}")

@router.get("/missing")
async def get_missing_dependencies(
    component_id: Optional[int] = Query(None),
    db: Session = Depends(get_db)
):
    """Get missing dependencies across components."""
    query = db.query(Dependency).filter(Dependency.is_missing == True)
    
    if component_id:
        query = query.filter(Dependency.from_component_id == component_id)
    
    missing_deps = query.all()
    
    # Group by reference name
    grouped_missing = {}
    for dep in missing_deps:
        ref_name = dep.reference_name
        if ref_name not in grouped_missing:
            grouped_missing[ref_name] = {
                "reference_name": ref_name,
                "dependency_type": dep.dependency_type,
                "referencing_components": [],
                "total_references": 0
            }
        
        grouped_missing[ref_name]["referencing_components"].append({
            "component_name": dep.from_component.name if dep.from_component else "Unknown",
            "component_id": dep.from_component_id,
            "line_number": dep.line_number,
            "context": dep.context
        })
        grouped_missing[ref_name]["total_references"] += 1
    
    return {
        "total_missing": len(missing_deps),
        "unique_missing": len(grouped_missing),
        "missing_dependencies": list(grouped_missing.values())
    }

@router.get("/graph/{component_id}")
async def get_dependency_graph(
    component_id: int,
    depth: int = Query(2, ge=1, le=3),
    db: Session = Depends(get_db)
):
    """Get dependency graph data for visualization."""
    component = db.query(Component).filter(Component.id == component_id).first()
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")
    
    try:
        analyzer = DependencyAnalyzer(db)
        network = await analyzer.analyze_dependencies_mcp(component_id, depth)
        
        # Convert to graph format for visualization
        nodes = []
        edges = []
        
        # Add root node
        nodes.append({
            "id": str(component_id),
            "label": component.name,
            "type": component.type,
            "status": component.status,
            "level": 0,
            "is_root": True
        })
        
        # Add dependency nodes and edges
        for dep in network["dependency_network"]["dependencies"]["outgoing"]:
            if "target_component" in dep:
                target = dep["target_component"]
                target_id = str(target["id"])
                
                # Add target node if not already added
                if not any(node["id"] == target_id for node in nodes):
                    nodes.append({
                        "id": target_id,
                        "label": target["name"],
                        "type": target["type"],
                        "status": target["status"],
                        "level": dep.get("depth", 1),
                        "is_root": False
                    })
                
                # Add edge
                edges.append({
                    "from": str(component_id),
                    "to": target_id,
                    "label": dep["type"],
                    "is_missing": dep.get("is_missing", False),
                    "line_number": dep.get("line_number"),
                    "context": dep.get("context", "")[:50] + "..." if dep.get("context") else ""
                })
            else:
                # Missing dependency - add as disconnected node
                missing_id = f"missing_{dep['reference_name']}"
                nodes.append({
                    "id": missing_id,
                    "label": dep["reference_name"],
                    "type": "missing",
                    "status": "missing",
                    "level": dep.get("depth", 1),
                    "is_root": False
                })
                
                edges.append({
                    "from": str(component_id),
                    "to": missing_id,
                    "label": dep["type"],
                    "is_missing": True,
                    "line_number": dep.get("line_number"),
                    "context": dep.get("context", "")[:50] + "..." if dep.get("context") else ""
                })
        
        # Add incoming dependencies
        for dep in network["dependency_network"]["dependencies"]["incoming"]:
            if "source_component" in dep:
                source = dep["source_component"]
                source_id = str(source["id"])
                
                # Add source node if not already added
                if not any(node["id"] == source_id for node in nodes):
                    nodes.append({
                        "id": source_id,
                        "label": source["name"],
                        "type": source["type"],
                        "status": source["status"],
                        "level": -dep.get("depth", 1),  # Negative level for incoming
                        "is_root": False
                    })
                
                # Add edge
                edges.append({
                    "from": source_id,
                    "to": str(component_id),
                    "label": dep["type"],
                    "is_missing": False,
                    "line_number": dep.get("line_number"),
                    "context": dep.get("context", "")[:50] + "..." if dep.get("context") else ""
                })
        
        return {
            "component_name": component.name,
            "graph_data": {
                "nodes": nodes,
                "edges": edges
            },
            "summary": {
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "missing_dependencies": len([e for e in edges if e["is_missing"]]),
                "max_depth": depth
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating dependency graph: {str(e)}")
