# app/api/database.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Dict, Any, Optional
import json
import os
from datetime import datetime

from app.database.connection import get_db
from app.models.component import Component, Field, Dependency, Analysis, ChatHistory

router = APIRouter()

class DatabaseSaveRequest(BaseModel):
    include_chat_history: bool = True
    include_analysis_results: bool = True
    export_format: str = "json"

@router.post("/save")
async def save_database(
    request: DatabaseSaveRequest,
    db: Session = Depends(get_db)
):
    """Save current database state."""
    try:
        # Gather all data
        components = db.query(Component).all()
        
        export_data = {
            "export_timestamp": datetime.utcnow().isoformat(),
            "version": "2.0.0",
            "components": [],
            "summary": {
                "total_components": len(components),
                "total_fields": 0,
                "total_dependencies": 0,
                "total_analyses": 0,
                "total_chat_messages": 0
            }
        }
        
        for component in components:
            component_data = {
                "id": component.id,
                "name": component.name,
                "type": component.type,
                "filename": component.filename,
                "business_purpose": component.business_purpose,
                "status": component.status,
                "field_count": component.field_count,
                "line_count": component.line_count,
                "file_size": component.file_size,
                "analysis_metadata": component.analysis_metadata,
                "created_at": component.created_at.isoformat() if component.created_at else None
            }
            
            # Add fields
            component_data["fields"] = [
                {
                    "name": field.name,
                    "level": field.level,
                    "pic_clause": field.pic_clause,
                    "data_type": field.data_type,
                    "usage_pattern": field.usage_pattern,
                    "business_purpose": field.business_purpose,
                    "line_number": field.line_number
                }
                for field in component.fields
            ]
            export_data["summary"]["total_fields"] += len(component_data["fields"])
            
            # Add dependencies
            component_data["dependencies"] = [
                {
                    "type": dep.dependency_type,
                    "reference_name": dep.reference_name,
                    "is_missing": dep.is_missing,
                    "line_number": dep.line_number,
                    "context": dep.context,
                    "interface_type": dep.interface_type
                }
                for dep in component.dependencies_from
            ]
            export_data["summary"]["total_dependencies"] += len(component_data["dependencies"])
            
            # Add analyses if requested
            if request.include_analysis_results:
                component_data["analyses"] = [
                    {
                        "type": analysis.analysis_type,
                        "result": analysis.result,
                        "confidence": analysis.confidence_score,
                        "created_at": analysis.created_at.isoformat() if analysis.created_at else None
                    }
                    for analysis in component.analyses
                ]
                export_data["summary"]["total_analyses"] += len(component_data["analyses"])
            
            export_data["components"].append(component_data)
        
        # Add chat history if requested
        if request.include_chat_history:
            chat_messages = db.query(ChatHistory).order_by(ChatHistory.created_at.desc()).limit(100).all()
            export_data["chat_history"] = [
                {
                    "session_id": chat.session_id,
                    "message": chat.message,
                    "sender": chat.sender,
                    "context_type": chat.context_type,
                    "selected_component_id": chat.selected_component_id,
                    "created_at": chat.created_at.isoformat() if chat.created_at else None
                }
                for chat in chat_messages
            ]
            export_data["summary"]["total_chat_messages"] = len(export_data["chat_history"])
        
        # Save to file
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"code_analyzer_backup_{timestamp}.json"
        filepath = os.path.join("data/database", filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)
        
        return {
            "status": "success",
            "filename": filename,
            "filepath": filepath,
            "summary": export_data["summary"]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database save failed: {str(e)}")

@router.get("/load")
async def load_database(
    filename: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Load database state from backup file."""
    try:
        # Find the most recent backup if no filename specified
        backup_dir = "data/database"
        if filename:
            filepath = os.path.join(backup_dir, filename)
        else:
            backup_files = [f for f in os.listdir(backup_dir) if f.startswith("code_analyzer_backup_") and f.endswith(".json")]
            if not backup_files:
                raise HTTPException(status_code=404, detail="No backup files found")
            
            backup_files.sort(reverse=True)  # Get most recent
            filepath = os.path.join(backup_dir, backup_files[0])
            filename = backup_files[0]
        
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail="Backup file not found")
        
        # Load data
        with open(filepath, 'r', encoding='utf-8') as f:
            import_data = json.load(f)
        
        # Clear existing data (optional - could be made configurable)
        db.query(ChatHistory).delete()
        db.query(Analysis).delete()
        db.query(Dependency).delete()
        db.query(Field).delete()
        db.query(Component).delete()
        db.commit()
        
        # Import components
        component_id_mapping = {}
        
        for comp_data in import_data.get("components", []):
            # Create component
            component = Component(
                name=comp_data["name"],
                type=comp_data["type"],
                filename=comp_data["filename"],
                business_purpose=comp_data.get("business_purpose"),
                status=comp_data.get("status", "analyzed"),
                field_count=comp_data.get("field_count", 0),
                line_count=comp_data.get("line_count", 0),
                file_size=comp_data.get("file_size", 0),
                analysis_metadata=comp_data.get("analysis_metadata")
            )
            db.add(component)
            db.flush()  # Get ID
            
            original_id = comp_data["id"]
            component_id_mapping[original_id] = component.id
            
            # Create fields
            for field_data in comp_data.get("fields", []):
                field = Field(
                    component_id=component.id,
                    name=field_data["name"],
                    level=field_data.get("level"),
                    pic_clause=field_data.get("pic_clause"),
                    data_type=field_data.get("data_type"),
                    usage_pattern=field_data.get("usage_pattern"),
                    business_purpose=field_data.get("business_purpose"),
                    line_number=field_data.get("line_number")
                )
                db.add(field)
            
            # Create dependencies
            for dep_data in comp_data.get("dependencies", []):
                dependency = Dependency(
                    from_component_id=component.id,
                    dependency_type=dep_data["type"],
                    reference_name=dep_data["reference_name"],
                    is_missing=dep_data.get("is_missing", True),
                    line_number=dep_data.get("line_number"),
                    context=dep_data.get("context"),
                    interface_type=dep_data.get("interface_type")
                )
                db.add(dependency)
            
            # Create analyses
            for analysis_data in comp_data.get("analyses", []):
                analysis = Analysis(
                    component_id=component.id,
                    analysis_type=analysis_data["type"],
                    result=analysis_data["result"],
                    confidence_score=analysis_data.get("confidence", 85)
                )
                db.add(analysis)
        
        # Import chat history
        for chat_data in import_data.get("chat_history", []):
            selected_comp_id = None
            if chat_data.get("selected_component_id"):
                selected_comp_id = component_id_mapping.get(chat_data["selected_component_id"])
            
            chat = ChatHistory(
                session_id=chat_data["session_id"],
                message=chat_data["message"],
                sender=chat_data["sender"],
                context_type=chat_data.get("context_type"),
                selected_component_id=selected_comp_id
            )
            db.add(chat)
        
        db.commit()
        
        return {
            "status": "success",
            "filename": filename,
            "summary": import_data.get("summary", {}),
            "components_loaded": len(import_data.get("components", [])),
            "chat_messages_loaded": len(import_data.get("chat_history", []))
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database load failed: {str(e)}")

@router.get("/backups")
async def list_backups():
    """List available backup files."""
    try:
        backup_dir = "data/database"
        if not os.path.exists(backup_dir):
            return {"backups": []}
        
        backup_files = [
            f for f in os.listdir(backup_dir) 
            if f.startswith("code_analyzer_backup_") and f.endswith(".json")
        ]
        
        backups = []
        for filename in sorted(backup_files, reverse=True):
            filepath = os.path.join(backup_dir, filename)
            stat = os.stat(filepath)
            
            backups.append({
                "filename": filename,
                "size_mb": round(stat.st_size / 1024 / 1024, 2),
                "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat()
            })
        
        return {"backups": backups}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listing backups: {str(e)}")
