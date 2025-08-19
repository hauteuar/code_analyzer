from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List
import aiofiles
import os
import asyncio
import logging

from app.database.connection import get_db
from app.services.file_processor import FileProcessor
from app.models.component import Component

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/upload")
async def upload_files(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """Upload and process files with ANTLR parsing."""
    processor = FileProcessor(db)
    results = []
    
    for file in files:
        try:
            # Read file content
            content = await file.read()
            
            # Process file with ANTLR parsers
            result = await processor.process_uploaded_file(content, file.filename)
            results.append(result)
            
        except Exception as e:
            logger.error(f"File processing failed for {file.filename}: {e}")
            results.append({
                'status': 'error',
                'filename': file.filename,
                'error': str(e)
            })
    
    return {
        'status': 'success',
        'files_processed': len(results),
        'results': results
    }

@router.get("/list")
async def list_uploaded_files(db: Session = Depends(get_db)):
    """List all uploaded files."""
    components = db.query(Component).all()
    
    return {
        'files': [
            {
                'id': comp.id,
                'filename': comp.filename,
                'name': comp.name,
                'type': comp.type,
                'status': comp.status,
                'size': comp.file_size,
                'lines': comp.line_count,
                'fields': comp.field_count,
                'created_at': comp.created_at.isoformat() if comp.created_at else None
            }
            for comp in components
        ]
    }

@router.delete("/{file_id}")
async def delete_file(file_id: int, db: Session = Depends(get_db)):
    """Delete uploaded file and its analysis."""
    try:
        component = db.query(Component).filter(Component.id == file_id).first()
        if not component:
            raise HTTPException(status_code=404, detail="File not found")
        
        # Delete file from filesystem
        if component.file_path and os.path.exists(component.file_path):
            os.remove(component.file_path)
        
        # Delete from database (cascading will handle related records)
        db.delete(component)
        db.commit()
        
        return {'status': 'success', 'message': f'File {component.filename} deleted'}
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error deleting file: {str(e)}")

@router.delete("/clear")
async def clear_all_files(db: Session = Depends(get_db)):
    """Clear all uploaded files and analysis data."""
    from app.models.component import Field, Dependency, Analysis, ChatHistory
    
    try:
        # Delete all records
        db.query(ChatHistory).delete()
        db.query(Analysis).delete()
        db.query(Dependency).delete()
        db.query(Field).delete()
        db.query(Component).delete()
        
        db.commit()
        
        # Clear upload directory
        upload_dir = "data/uploads"
        if os.path.exists(upload_dir):
            for file in os.listdir(upload_dir):
                file_path = os.path.join(upload_dir, file)
                if os.path.isfile(file_path):
                    os.remove(file_path)
        
        return {'status': 'success', 'message': 'All files cleared'}
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error clearing files: {str(e)}")

# app/api/components.py