from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional

from app.database.connection import get_db
from app.services.component_analyzer import ComponentAnalyzer
from app.services.file_processor import ComponentDiscovery
from app.models.component import Component

router = APIRouter()

class ComponentAnalysisRequest(BaseModel):
    component_id: int
    analysis_type: str = "business_logic"
    include_context: bool = True

@router.post("/discover")
async def discover_components(db: Session = Depends(get_db)):
    """Discover and analyze all components using ANTLR parsing results."""
    discovery = ComponentDiscovery(db)
    result = await discovery.discover_all_components()
    
    return {
        'status': 'success',
        'components': result['components'],
        'metrics': result['metrics']
    }

@router.get("/list")
async def list_components(
    component_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    business_area: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """List components with optional filtering."""
    query = db.query(Component)
    
    if component_type:
        query = query.filter(Component.type == component_type)
    
    if status:
        query = query.filter(Component.status == status)
    
    components = query.all()
    
    # Filter by business area if specified
    if business_area:
        components = [c for c in components if business_area.lower() in (c.business_purpose or '').lower()]
    
    return {
        'components': [
            {
                'id': comp.id,
                'name': comp.name,
                'type': comp.type,
                'business_purpose': comp.business_purpose,
                'status': comp.status,
                'field_count': comp.field_count,
                'line_count': comp.line_count,
                'file_size': comp.file_size,
                'complexity': comp.analysis_metadata.get('complexity', {}) if comp.analysis_metadata else {},
                'created_at': comp.created_at.isoformat() if comp.created_at else None
            }
            for comp in components
        ]
    }

@router.get("/{component_id}")
async def get_component_details(component_id: int, db: Session = Depends(get_db)):
    """Get detailed information about a component."""
    component = db.query(Component).filter(Component.id == component_id).first()
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")
    
    # Get fields
    fields = [
        {
            'id': field.id,
            'name': field.name,
            'level': field.level,
            'pic_clause': field.pic_clause,
            'data_type': field.data_type,
            'usage_pattern': field.usage_pattern,
            'business_purpose': field.business_purpose,
            'line_number': field.line_number,
            'value_clause': field.value_clause,
            'occurs_clause': field.occurs_clause
        }
        for field in component.fields
    ]
    
    # Get dependencies
    dependencies_from = [
        {
            'id': dep.id,
            'type': dep.dependency_type,
            'reference_name': dep.reference_name,
            'is_missing': dep.is_missing,
            'line_number': dep.line_number,
            'context': dep.context,
            'interface_type': dep.interface_type
        }
        for dep in component.dependencies_from
    ]
    
    dependencies_to = [
        {
            'id': dep.id,
            'type': dep.dependency_type,
            'from_component_name': dep.from_component.name if dep.from_component else 'Unknown',
            'line_number': dep.line_number,
            'context': dep.context
        }
        for dep in component.dependencies_to
    ]
    
    # Get recent analyses
    recent_analyses = [
        {
            'id': analysis.id,
            'type': analysis.analysis_type,
            'result': analysis.result,
            'confidence': analysis.confidence_score,
            'created_at': analysis.created_at.isoformat() if analysis.created_at else None
        }
        for analysis in component.analyses[-5:]  # Last 5 analyses
    ]
    
    return {
        'component': {
            'id': component.id,
            'name': component.name,
            'type': component.type,
            'filename': component.filename,
            'business_purpose': component.business_purpose,
            'status': component.status,
            'field_count': component.field_count,
            'line_count': component.line_count,
            'file_size': component.file_size,
            'analysis_metadata': component.analysis_metadata,
            'parse_tree': component.parse_tree,
            'created_at': component.created_at.isoformat() if component.created_at else None,
            'updated_at': component.updated_at.isoformat() if component.updated_at else None
        },
        'fields': fields,
        'dependencies_from': dependencies_from,
        'dependencies_to': dependencies_to,
        'recent_analyses': recent_analyses
    }

@router.post("/{component_id}/analyze")
async def analyze_component(
    component_id: int,
    request: ComponentAnalysisRequest,
    db: Session = Depends(get_db)
):
    """Perform detailed analysis on a specific component using MCP."""
    try:
        from app.services.mcp_agent import mcp_agent
        
        # Use MCP agent for analysis
        result = await mcp_agent._execute_tool("analyze_component", {
            "component_id": component_id,
            "analysis_type": request.analysis_type
        })
        
        return {
            'status': 'success',
            'component_id': component_id,
            'analysis_type': request.analysis_type,
            'analysis': result
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Component analysis failed: {str(e)}")

@router.get("/{component_id}/source")
async def get_component_source(component_id: int, db: Session = Depends(get_db)):
    """Get source code for component."""
    component = db.query(Component).filter(Component.id == component_id).first()
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")
    
    try:
        if component.file_path and os.path.exists(component.file_path):
            with open(component.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                source_code = f.read()
            
            return {
                'component_name': component.name,
                'filename': component.filename,
                'source_code': source_code,
                'line_count': len(source_code.split('\n')),
                'file_size': len(source_code.encode('utf-8'))
            }
        else:
            raise HTTPException(status_code=404, detail="Source file not found")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading source code: {str(e)}")

