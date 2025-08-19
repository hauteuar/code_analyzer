# app/main.py
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from sqlalchemy.orm import Session
import uvicorn
import os
from pathlib import Path
import json
import asyncio
import logging

from app.database.connection import get_db, engine
from app.models.component import Base
from app.api import files, components, dependencies, fields, chat, database, export
from app.services.mcp_agent import MCPAgent
from app.services.agentic_analyzer import AgenticAnalyzer
from app.utils.logger import setup_logging

# Setup logging
setup_logging()
logger = logging.getLogger(__name__)

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Enhanced Code Analyzer API with MCP",
    description="COBOL, JCL, and Mainframe Code Analysis System with Model Context Protocol",
    version="2.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create directories
os.makedirs("data/uploads", exist_ok=True)
os.makedirs("data/analysis_results", exist_ok=True)
os.makedirs("data/database", exist_ok=True)
os.makedirs("static", exist_ok=True)

# Static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# API Routes
app.include_router(files.router, prefix="/api/files", tags=["files"])
app.include_router(components.router, prefix="/api/components", tags=["components"])
app.include_router(dependencies.router, prefix="/api/dependencies", tags=["dependencies"])
app.include_router(fields.router, prefix="/api/fields", tags=["fields"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(database.router, prefix="/api/database", tags=["database"])
app.include_router(export.router, prefix="/api/export", tags=["export"])

@app.on_startup
async def startup_event():
    """Initialize MCP Agent on startup."""
    try:
        from app.services.mcp_agent import mcp_agent
        await mcp_agent.initialize()
        logger.info("MCP Agent initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize MCP Agent: {e}")

@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the frontend HTML file."""
    html_file = Path("static/index.html")
    if html_file.exists():
        return FileResponse("static/index.html")
    return """
    <h1>Enhanced Code Analyzer API with MCP</h1>
    <p>Backend is running successfully!</p>
    <p>Place your frontend HTML file in the static directory as index.html</p>
    <a href="/docs">API Documentation</a>
    """

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy", 
        "message": "Enhanced Code Analyzer API with MCP is running",
        "mcp_status": "active",
        "version": "2.0.0"
    }

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )