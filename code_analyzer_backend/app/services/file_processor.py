# app/services/file_processor.py - Updated with enhanced analyzers and chunking
import os
import tempfile
import shutil
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
from sqlalchemy.orm import Session

# Import enhanced analyzers
from app.parsers.cobol.enhanced_cobol_analyzer import EnhancedCobolAnalyzer
from app.parsers.jcl.jcl_analyzer import JclAnalyzer
from app.parsers.db2.db2_analyzer import Db2Analyzer
from app.models.component import Component, Field, Dependency, Analysis
from app.utils.llm_client import LLMClient
from app.utils.helpers import generate_friendly_name, calculate_file_hash

logger = logging.getLogger(__name__)

class FileProcessor:
    """Enhanced file processing service with ANTLR parsers and chunking support."""
    
    def __init__(self, db: Session):
        self.db = db
        self.upload_dir = Path("data/uploads")
        self.upload_dir.mkdir(exist_ok=True)
        
        # Enhanced parser mappings with chunking support
        self.parsers = {
            '.cbl': self._process_cobol_file,
            '.cob': self._process_cobol_file,
            '.cobol': self._process_cobol_file,
            '.cpy': self._process_copybook_file,
            '.copy': self._process_copybook_file,
            '.jcl': self._process_jcl_file,
            '.job': self._process_jcl_file,
            '.proc': self._process_jcl_file,
            '.sql': self._process_db2_file,
            '.db2': self._process_db2_file,
            '.xml': self._process_xml_file,
            '.cics': self._process_cics_file,
            '.mq': self._process_mq_file
        }
        
        # Initialize LLM client with chunking support
        self.llm_client = LLMClient()
        
        # File size thresholds for different processing strategies
        self.SMALL_FILE_THRESHOLD = 50000      # 50KB - standard processing
        self.LARGE_FILE_THRESHOLD = 500000     # 500KB - chunked processing
        self.MAX_FILE_SIZE = 5000000           # 5MB - maximum allowed
        
    async def process_uploaded_file(self, file_content: bytes, filename: str) -> Dict[str, Any]:
        """Process uploaded file with enhanced analysis and chunking."""
        try:
            file_ext = Path(filename).suffix.lower()
            
            if file_ext not in self.parsers:
                raise ValueError(f"Unsupported file type: {file_ext}")
            
            # Check file size
            file_size = len(file_content)
            if file_size > self.MAX_FILE_SIZE:
                raise ValueError(f"File too large ({file_size} bytes). Maximum allowed: {self.MAX_FILE_SIZE} bytes")
            
            # Save file to uploads directory
            file_path = self.upload_dir / filename
            with open(file_path, 'wb') as f:
                f.write(file_content)
            
            # Determine processing strategy based on file size
            processing_strategy = self._determine_processing_strategy(file_size)
            logger.info(f"Processing {filename} using {processing_strategy} strategy (size: {file_size} bytes)")
            
            # Process file with appropriate parser
            content_str = file_content.decode('utf-8', errors='ignore')
            result = await self.parsers[file_ext](content_str, filename, str(file_path), processing_strategy)
            
            # Store results in database with enhanced metadata
            await self._store_analysis_results(result, filename, file_path, file_content, processing_strategy)
            
            return {
                'status': 'success',
                'filename': filename,
                'file_type': file_ext,
                'file_size': file_size,
                'processing_strategy': processing_strategy,
                'components_found': len(result.get('components', [])),
                'fields_found': len(result.get('fields', [])),
                'dependencies_found': len(result.get('dependencies', [])),
                'analysis_metadata': result.get('analysis_metadata', {})
            }
            
        except Exception as e:
            # Store error in database
            await self._store_error(filename, str(file_path) if 'file_path' in locals() else '', str(e))
            raise Exception(f"Error processing {filename}: {str(e)}")
    
    def _determine_processing_strategy(self, file_size: int) -> str:
        """Determine processing strategy based on file size."""
        if file_size <= self.SMALL_FILE_THRESHOLD:
            return "standard"
        elif file_size <= self.LARGE_FILE_THRESHOLD:
            return "optimized"
        else:
            return "chunked"
    
    async def _process_cobol_file(self, content: str, filename: str, file_path: str, strategy: str) -> Dict[str, Any]:
        """Process COBOL file using enhanced analyzer with column support."""
        try:
            logger.info(f"Processing COBOL file {filename} with {strategy} strategy")
            
            # Use enhanced COBOL analyzer
            analyzer = EnhancedCobolAnalyzer()
            
            # Set strategy-specific options
            if strategy == "chunked":
                # For very large files, the analyzer will automatically use chunking
                result = await asyncio.create_task(
                    self._run_cobol_analysis_chunked(analyzer, content, filename)
                )
            else:
                # Standard or optimized processing
                result = analyzer.analyze_cobol_source(content, filename)
            
            # Enhance with LLM analysis for business purposes (with chunking support)
            if result.get('components') and strategy != "chunked":
                result = await self._enhance_with_llm_analysis(result, content[:10000])  # First 10KB for context
            
            return result
            
        except Exception as e:
            logger.error(f"COBOL processing failed: {e}")
            raise Exception(f"COBOL parsing error: {str(e)}")
    
    async def _run_cobol_analysis_chunked(self, analyzer: EnhancedCobolAnalyzer, content: str, filename: str) -> Dict[str, Any]:
        """Run COBOL analysis in a separate task to handle large files."""
        import asyncio
        
        def analyze_sync():
            return analyzer.analyze_cobol_source(content, filename)
        
        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, analyze_sync)
    
    async def _process_copybook_file(self, content: str, filename: str, file_path: str, strategy: str) -> Dict[str, Any]:
        """Process copybook file (uses COBOL analyzer with copybook context)."""
        try:
            logger.info(f"Processing copybook file {filename}")
            
            # Use enhanced COBOL analyzer for copybooks
            analyzer = EnhancedCobolAnalyzer()
            result = analyzer.analyze_cobol_source(content, filename)
            
            # Mark as copybook type
            for component in result.get('components', []):
                component['type'] = 'copybook'
                component['business_purpose'] = f"Data structure definition: {component['name']}"
            
            return result
            
        except Exception as e:
            logger.error(f"Copybook processing failed: {e}")
            raise Exception(f"Copybook parsing error: {str(e)}")
    
    async def _process_jcl_file(self, content: str, filename: str, file_path: str, strategy: str) -> Dict[str, Any]:
        """Process JCL file using ANTLR parser."""
        try:
            from app.parsers.jcl.JclLexer import JclLexer
            from app.parsers.jcl.JclParser import JclParser
            from antlr4 import InputStream, CommonTokenStream
            
            logger.info(f"Processing JCL file {filename}")
            
            # For large JCL files, process in chunks
            if strategy == "chunked":
                return await self._process_jcl_chunked(content, filename)
            
            # Standard JCL processing
            input_stream = InputStream(content)
            lexer = JclLexer(input_stream)
            stream = CommonTokenStream(lexer)
            parser = JclParser(stream)
            
            tree = parser.jclJob()
            
            analyzer = JclAnalyzer()
            jobs = analyzer.extract_jobs(tree)
            steps = analyzer.extract_steps(tree)
            datasets = analyzer.extract_datasets(tree)
            
            return {
                'file_type': 'jcl',
                'components': jobs + steps,
                'fields': [],  # JCL doesn't have fields like COBOL
                'dependencies': analyzer.dependencies,
                'datasets': datasets,
                'parse_tree_info': {
                    'parsing_method': 'standard',
                    'chunks_processed': 1
                },
                'line_count': len(content.split('\n')),
                'file_size': len(content.encode('utf-8')),
                'analysis_metadata': {
                    'jcl_jobs': len(jobs),
                    'jcl_steps': len(steps),
                    'datasets_referenced': len(datasets)
                }
            }
            
        except Exception as e:
            logger.error(f"JCL processing failed: {e}")
            raise Exception(f"JCL parsing error: {str(e)}")
    
    async def _process_jcl_chunked(self, content: str, filename: str) -> Dict[str, Any]:
        """Process large JCL file in chunks."""
        try:
            # Split JCL by job boundaries
            job_chunks = self._split_jcl_by_jobs(content)
            
            all_jobs = []
            all_steps = []
            all_datasets = []
            all_dependencies = []
            
            for chunk in job_chunks:
                try:
                    input_stream = InputStream(chunk['content'])
                    lexer = JclLexer(input_stream)
                    stream = CommonTokenStream(lexer)
                    parser = JclParser(stream)
                    
                    tree = parser.jclJob()
                    
                    analyzer = JclAnalyzer()
                    jobs = analyzer.extract_jobs(tree)
                    steps = analyzer.extract_steps(tree)
                    datasets = analyzer.extract_datasets(tree)
                    
                    all_jobs.extend(jobs)
                    all_steps.extend(steps)
                    all_datasets.extend(datasets)
                    all_dependencies.extend(analyzer.dependencies)
                    
                except Exception as e:
                    logger.warning(f"Error processing JCL chunk: {e}")
                    continue
            
            return {
                'file_type': 'jcl',
                'components': all_jobs + all_steps,
                'fields': [],
                'dependencies': all_dependencies,
                'datasets': all_datasets,
                'parse_tree_info': {
                    'parsing_method': 'chunked',
                    'chunks_processed': len(job_chunks)
                },
                'line_count': len(content.split('\n')),
                'file_size': len(content.encode('utf-8')),
                'analysis_metadata': {
                    'jcl_jobs': len(all_jobs),
                    'jcl_steps': len(all_steps),
                    'datasets_referenced': len(all_datasets),
                    'chunked_processing': True
                }
            }
            
        except Exception as e:
            logger.error(f"Chunked JCL processing failed: {e}")
            raise Exception(f"JCL chunked parsing error: {str(e)}")
    
    def _split_jcl_by_jobs(self, content: str) -> List[Dict[str, Any]]:
        """Split JCL content by job boundaries."""
        chunks = []
        lines = content.split('\n')
        current_job = []
        job_start_line = 0
        
        for i, line in enumerate(lines):
            # Look for job card (//JOBNAME JOB ...)
            if line.startswith('//') and ' JOB ' in line.upper():
                if current_job:
                    # Save previous job
                    chunks.append({
                        'content': '\n'.join(current_job),
                        'start_line': job_start_line,
                        'end_line': i - 1,
                        'line_count': len(current_job)
                    })
                
                # Start new job
                current_job = [line]
                job_start_line = i
            else:
                current_job.append(line)
        
        # Add final job
        if current_job:
            chunks.append({
                'content': '\n'.join(current_job),
                'start_line': job_start_line,
                'end_line': len(lines) - 1,
                'line_count': len(current_job)
            })
        
        return chunks if chunks else [{'content': content, 'start_line': 0, 'end_line': len(lines), 'line_count': len(lines)}]
    
    async def _process_db2_file(self, content: str, filename: str, file_path: str, strategy: str) -> Dict[str, Any]:
        """Process DB2 SQL file using ANTLR parser."""
        try:
            from app.parsers.db2.Db2Lexer import Db2Lexer
            from app.parsers.db2.Db2Parser import Db2Parser
            from antlr4 import InputStream, CommonTokenStream
            
            logger.info(f"Processing DB2 file {filename}")
            
            input_stream = InputStream(content)
            lexer = Db2Lexer(input_stream)
            stream = CommonTokenStream(lexer)
            parser = Db2Parser(stream)
            
            tree = parser.sqlScript()
            
            analyzer = Db2Analyzer()
            tables = analyzer.extract_tables(tree)
            procedures = analyzer.extract_procedures(tree)
            queries = analyzer.extract_queries(tree)
            
            return {
                'file_type': 'db2',
                'components': tables + procedures,
                'fields': [],
                'dependencies': analyzer.dependencies if hasattr(analyzer, 'dependencies') else [],
                'queries': queries,
                'parse_tree_info': {
                    'parsing_method': 'standard' if strategy != 'chunked' else 'chunked',
                    'chunks_processed': 1
                },
                'line_count': len(content.split('\n')),
                'file_size': len(content.encode('utf-8')),
                'analysis_metadata': {
                    'tables_found': len(tables),
                    'procedures_found': len(procedures),
                    'queries_found': len(queries)
                }
            }
            
        except Exception as e:
            logger.error(f"DB2 processing failed: {e}")
            raise Exception(f"DB2 parsing error: {str(e)}")
    
    async def _process_xml_file(self, content: str, filename: str, file_path: str, strategy: str) -> Dict[str, Any]:
        """Process XML file with basic structure analysis."""
        try:
            import xml.etree.ElementTree as ET
            
            logger.info(f"Processing XML file {filename}")
            
            # Basic XML parsing
            root = ET.fromstring(content)
            
            # Extract basic structure information
            elements = []
            for elem in root.iter():
                if elem.tag and elem.tag not in [e['name'] for e in elements]:
                    elements.append({
                        'name': elem.tag,
                        'type': 'xml_element',
                        'attributes': list(elem.attrib.keys()),
                        'has_text': bool(elem.text and elem.text.strip())
                    })
            
            return {
                'file_type': 'xml',
                'components': elements,
                'fields': [],
                'dependencies': [],
                'line_count': len(content.split('\n')),
                'file_size': len(content.encode('utf-8')),
                'analysis_metadata': {
                    'root_element': root.tag,
                    'total_elements': len(list(root.iter())),
                    'unique_elements': len(elements)
                }
            }
            
        except Exception as e:
            logger.error(f"XML processing failed: {e}")
            # Return basic file info on XML parsing failure
            return {
                'file_type': 'xml',
                'components': [{'name': filename, 'type': 'xml_file', 'status': 'parse_error'}],
                'fields': [],
                'dependencies': [],
                'error': str(e),
                'line_count': len(content.split('\n')),
                'file_size': len(content.encode('utf-8'))
            }
    
    async def _process_cics_file(self, content: str, filename: str, file_path: str, strategy: str) -> Dict[str, Any]:
        """Process CICS file with pattern-based analysis."""
        try:
            logger.info(f"Processing CICS file {filename}")
            
            # Pattern-based CICS command extraction
            cics_commands = []
            lines = content.split('\n')
            
            for line_num, line in enumerate(lines, 1):
                if 'EXEC CICS' in line.upper():
                    # Extract CICS command
                    command_match = re.search(r'EXEC\s+CICS\s+(\w+)', line.upper())
                    if command_match:
                        command = command_match.group(1)
                        cics_commands.append({
                            'name': f"CICS-{command}-{line_num}",
                            'type': 'cics_command',
                            'command': command,
                            'line_number': line_num,
                            'context': line.strip()
                        })
            
            return {
                'file_type': 'cics',
                'components': cics_commands,
                'fields': [],
                'dependencies': [],
                'line_count': len(lines),
                'file_size': len(content.encode('utf-8')),
                'analysis_metadata': {
                    'cics_commands_found': len(cics_commands),
                    'command_types': list(set(cmd['command'] for cmd in cics_commands))
                }
            }
            
        except Exception as e:
            logger.error(f"CICS processing failed: {e}")
            return {
                'file_type': 'cics',
                'components': [{'name': filename, 'type': 'cics_file', 'status': 'parse_error'}],
                'fields': [],
                'dependencies': [],
                'error': str(e)
            }
    
    async def _process_mq_file(self, content: str, filename: str, file_path: str, strategy: str) -> Dict[str, Any]:
        """Process MQ file with pattern-based analysis."""
        try:
            logger.info(f"Processing MQ file {filename}")
            
            # Pattern-based MQ call extraction
            mq_calls = []
            lines = content.split('\n')
            
            mq_functions = ['MQCONN', 'MQDISC', 'MQOPEN', 'MQCLOSE', 'MQGET', 'MQPUT', 'MQINQ', 'MQSET']
            
            for line_num, line in enumerate(lines, 1):
                line_upper = line.upper()
                for func in mq_functions:
                    if func in line_upper:
                        mq_calls.append({
                            'name': f"MQ-{func}-{line_num}",
                            'type': 'mq_call',
                            'function': func,
                            'line_number': line_num,
                            'context': line.strip()
                        })
                        break
            
            return {
                'file_type': 'mq',
                'components': mq_calls,
                'fields': [],
                'dependencies': [],
                'line_count': len(lines),
                'file_size': len(content.encode('utf-8')),
                'analysis_metadata': {
                    'mq_calls_found': len(mq_calls),
                    'mq_functions': list(set(call['function'] for call in mq_calls))
                }
            }
            
        except Exception as e:
            logger.error(f"MQ processing failed: {e}")
            return {
                'file_type': 'mq',
                'components': [{'name': filename, 'type': 'mq_file', 'status': 'parse_error'}],
                'fields': [],
                'dependencies': [],
                'error': str(e)
            }
    
    async def _enhance_with_llm_analysis(self, result: Dict[str, Any], context: str) -> Dict[str, Any]:
        """Enhance analysis results with LLM insights using chunking."""
        try:
            if not result.get('components'):
                return result
            
            # Use LLM client with chunking support
            for component in result['components']:
                if not component.get('business_purpose') or 'business logic component' in component.get('business_purpose', '').lower():
                    
                    # Build prompt for LLM analysis
                    prompt = f"""
Analyze this COBOL component and provide a clear business purpose:

Component Name: {component['name']}
Component Type: {component.get('type', 'unknown')}
File Context: {context}

Provide a concise business purpose in JSON format:
{{"business_purpose": "Clear description of what this component does in business terms"}}
"""
                    
                    messages = [
                        {"role": "system", "content": "You are a COBOL business analyst expert."},
                        {"role": "user", "content": prompt}
                    ]
                    
                    # LLM client will handle chunking automatically if prompt is too large
                    response = await self.llm_client.chat_completion(messages, temperature=0.1)
                    
                    try:
                        if response.get('content'):
                            import json
                            llm_result = json.loads(response['content'])
                            if 'business_purpose' in llm_result:
                                component['business_purpose'] = llm_result['business_purpose']
                                component['enhanced_by_llm'] = True
                    except:
                        # Keep original purpose if LLM enhancement fails
                        pass
            
            return result
            
        except Exception as e:
            logger.warning(f"LLM enhancement failed: {e}")
            return result
    
    async def _store_analysis_results(self, result: Dict[str, Any], filename: str, file_path: Path, content: bytes, strategy: str):
        """Store analysis results in database with enhanced metadata."""
        try:
            # Create component records
            for component_data in result.get('components', []):
                component = Component(
                    name=component_data.get('name', 'Unknown'),
                    type=component_data.get('type', 'unknown'),
                    filename=filename,
                    file_path=str(file_path),
                    file_size=len(content),
                    line_count=result.get('line_count', 0),
                    field_count=len([f for f in result.get('fields', []) if f.get('component_name') == component_data.get('name')]),
                    business_purpose=component_data.get('business_purpose'),
                    status='analyzed',
                    parse_tree=result.get('parse_tree_info'),
                    analysis_metadata={
                        'processing_strategy': strategy,
                        'file_type': result.get('file_type'),
                        'enhanced_by_llm': component_data.get('enhanced_by_llm', False),
                        'complexity': result.get('complexity', {}),
                        'column_format_handled': result.get('analysis_metadata', {}).get('column_format_handled', False),
                        **result.get('analysis_metadata', {})
                    }
                )
                
                self.db.add(component)
                self.db.flush()  # Get the ID
                
                # Create field records with enhanced metadata
                for field_data in result.get('fields', []):
                    if field_data.get('component_name') == component_data.get('name'):
                        field = Field(
                            component_id=component.id,
                            name=field_data.get('name'),
                            level=field_data.get('level'),
                            pic_clause=field_data.get('pic_clause'),
                            data_type=field_data.get('data_type'),
                            usage_pattern=field_data.get('usage_pattern', 'REFERENCE'),
                            business_purpose=field_data.get('business_purpose'),
                            line_number=field_data.get('line_number'),
                            value_clause=field_data.get('value_clause'),
                            occurs_clause=field_data.get('occurs_clause'),
                            parent_field_id=self._resolve_parent_field_id(field_data, component.id) if field_data.get('parent_field') else None
                        )
                        self.db.add(field)
                
                # Create dependency records
                for dep_data in result.get('dependencies', []):
                    if dep_data.get('from_component') == component_data.get('name'):
                        dependency = Dependency(
                            from_component_id=component.id,
                            dependency_type=dep_data.get('type'),
                            reference_name=dep_data.get('reference_name'),
                            line_number=dep_data.get('line_number'),
                            context=dep_data.get('context'),
                            is_missing=dep_data.get('is_missing', True),
                            interface_type=dep_data.get('interface_type')
                        )
                        self.db.add(dependency)
            
            self.db.commit()
            logger.info(f"Successfully stored analysis results for {filename}")
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Database storage error: {e}")
            raise Exception(f"Database storage error: {str(e)}")
    
    def _resolve_parent_field_id(self, field_data: Dict[str, Any], component_id: int) -> Optional[int]:
        """Resolve parent field ID from field hierarchy."""
        parent_name = field_data.get('parent_field')
        if not parent_name:
            return None
        
        parent_field = self.db.query(Field).filter(
            Field.component_id == component_id,
            Field.name == parent_name
        ).first()
        
        return parent_field.id if parent_field else None
    
    async def _store_error(self, filename: str, file_path: str, error_message: str):
        """Store parsing error in database."""
        try:
            component = Component(
                name=Path(filename).stem,
                type='unknown',
                filename=filename,
                file_path=file_path,
                status='error',
                analysis_metadata={
                    'error': error_message,
                    'processing_failed': True
                }
            )
            
            self.db.add(component)
            self.db.commit()
            logger.info(f"Stored error record for {filename}")
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error storing error record: {str(e)}")

# Enhanced ComponentDiscovery with chunking awareness
class ComponentDiscovery:
    """Enhanced service for discovering and analyzing components."""
    
    def __init__(self, db: Session):
        self.db = db
    
    async def discover_all_components(self) -> Dict[str, Any]:
        """Discover all components from uploaded files with enhanced metrics."""
        components = self.db.query(Component).all()
        
        # Update component relationships
        await self._resolve_dependencies(components)
        
        # Generate friendly names for components without proper purposes
        await self._generate_friendly_names(components)
        
        # Calculate enhanced metrics
        metrics = self._calculate_enhanced_system_metrics(components)
        
        return {
            'components': [self._serialize_enhanced_component(comp) for comp in components],
            'metrics': metrics
        }
    
    async def _resolve_dependencies(self, components: List[Component]):
        """Resolve missing dependencies by matching component names."""
        component_map = {comp.name: comp for comp in components}
        
        dependencies = self.db.query(Dependency).filter(Dependency.is_missing == True).all()
        
        resolved_count = 0
        for dep in dependencies:
            if dep.reference_name in component_map:
                dep.to_component_id = component_map[dep.reference_name].id
                dep.is_missing = False
                resolved_count += 1
        
        if resolved_count > 0:
            self.db.commit()
            logger.info(f"Resolved {resolved_count} dependencies")
    
    async def _generate_friendly_names(self, components: List[Component]):
        """Generate friendly names for components if not already set."""
        update_count = 0
        for comp in components:
            if (not comp.business_purpose or 
                comp.business_purpose.startswith("Business logic component:") or
                comp.business_purpose.startswith("business logic component:")):
                
                comp.business_purpose = generate_friendly_name(comp.name, comp.type)
                update_count += 1
        
        if update_count > 0:
            self.db.commit()
            logger.info(f"Updated {update_count} component business purposes")
    
    def _calculate_enhanced_system_metrics(self, components: List[Component]) -> Dict[str, Any]:
        """Calculate enhanced system-wide metrics."""
        total_components = len(components)
        analyzed_components = len([c for c in components if c.status == 'analyzed'])
        error_components = len([c for c in components if c.status == 'error'])
        
        total_fields = sum(c.field_count or 0 for c in components)
        total_lines = sum(c.line_count or 0 for c in components)
        total_size = sum(c.file_size or 0 for c in components)
        
        # Component type breakdown
        type_breakdown = {}
        for comp in components:
            type_breakdown[comp.type] = type_breakdown.get(comp.type, 0) + 1
        
        # Processing strategy breakdown
        processing_strategies = {}
        enhanced_by_llm = 0
        chunked_processing = 0
        
        for comp in components:
            if comp.analysis_metadata:
                strategy = comp.analysis_metadata.get('processing_strategy', 'unknown')
                processing_strategies[strategy] = processing_strategies.get(strategy, 0) + 1
                
                if comp.analysis_metadata.get('enhanced_by_llm'):
                    enhanced_by_llm += 1
                
                if comp.analysis_metadata.get('chunked_processing'):
                    chunked_processing += 1
        
        # Dependency metrics
        total_dependencies = self.db.query(Dependency).count()
        missing_dependencies = self.db.query(Dependency).filter(Dependency.is_missing == True).count()
        resolved_dependencies = total_dependencies - missing_dependencies
        
        # Field usage pattern breakdown
        field_usage_patterns = {}
        all_fields = self.db.query(Field).all()
        for field in all_fields:
            pattern = field.usage_pattern or 'UNKNOWN'
            field_usage_patterns[pattern] = field_usage_patterns.get(pattern, 0) + 1
        
        return {
            'total_components': total_components,
            'analyzed_components': analyzed_components,
            'error_components': error_components,
            'total_fields': total_fields,
            'total_lines': total_lines,
            'total_size_mb': round(total_size / 1024 / 1024, 2),
            'type_breakdown': type_breakdown,
            'processing_strategies': processing_strategies,
            'enhanced_by_llm': enhanced_by_llm,
            'chunked_processing_used': chunked_processing,
            'total_dependencies': total_dependencies,
            'missing_dependencies': missing_dependencies,
            'resolved_dependencies': resolved_dependencies,
            'dependency_resolution_rate': round((resolved_dependencies / total_dependencies * 100) if total_dependencies > 0 else 0, 1),
            'field_usage_patterns': field_usage_patterns,
            'analysis_completion': round((analyzed_components / total_components * 100) if total_components > 0 else 0, 1),
            'system_health': {
                'parsing_success_rate': round((analyzed_components / total_components * 100) if total_components > 0 else 0, 1),
                'average_file_size_kb': round((total_size / total_components / 1024) if total_components > 0 else 0, 1),
                'large_files_processed': chunked_processing,
                'llm_enhancement_usage': round((enhanced_by_llm / total_components * 100) if total_components > 0 else 0, 1)
            }
        }
    
    def _serialize_enhanced_component(self, component: Component) -> Dict[str, Any]:
        """Serialize component for API response with enhanced metadata."""
        return {
            'id': component.id,
            'name': component.name,
            'type': component.type,
            'filename': component.filename,
            'file_size': component.file_size,
            'line_count': component.line_count,
            'field_count': component.field_count,
            'business_purpose': component.business_purpose,
            'status': component.status,
            'created_at': component.created_at.isoformat() if component.created_at else None,
            'dependencies_count': len(component.dependencies_from),
            'complexity': component.analysis_metadata.get('complexity', {}) if component.analysis_metadata else {},
            'enhanced_metadata': {
                'processing_strategy': component.analysis_metadata.get('processing_strategy', 'unknown') if component.analysis_metadata else 'unknown',
                'enhanced_by_llm': component.analysis_metadata.get('enhanced_by_llm', False) if component.analysis_metadata else False,
                'column_format_handled': component.analysis_metadata.get('column_format_handled', False) if component.analysis_metadata else False,
                'chunked_processing': component.analysis_metadata.get('chunked_processing', False) if component.analysis_metadata else False,
                'field_hierarchy_built': component.analysis_metadata.get('field_hierarchy_built', False) if component.analysis_metadata else False
            }
        }

# Helper class for managing file processing workflows
class ProcessingWorkflowManager:
    """Manage complex file processing workflows with chunking and error recovery."""
    
    def __init__(self, db: Session):
        self.db = db
        self.processor = FileProcessor(db)
        self.discovery = ComponentDiscovery(db)
        
    async def process_multiple_files(self, files_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Process multiple files with intelligent batching and error recovery."""
        results = []
        total_size = sum(len(f['content']) for f in files_data)
        
        # Determine batch processing strategy
        if total_size > 10 * 1024 * 1024:  # 10MB total
            logger.info("Large batch detected, using sequential processing")
            strategy = "sequential"
        else:
            logger.info("Normal batch size, using parallel processing")
            strategy = "parallel"
        
        if strategy == "sequential":
            # Process files one by one for large batches
            for file_data in files_data:
                try:
                    result = await self.processor.process_uploaded_file(
                        file_data['content'], file_data['filename']
                    )
                    results.append(result)
                except Exception as e:
                    results.append({
                        'status': 'error',
                        'filename': file_data['filename'],
                        'error': str(e)
                    })
        else:
            # Process files in parallel for smaller batches
            import asyncio
            tasks = []
            for file_data in files_data:
                task = self.processor.process_uploaded_file(
                    file_data['content'], file_data['filename']
                )
                tasks.append(task)
            
            # Wait for all tasks with error handling
            for i, task in enumerate(asyncio.as_completed(tasks)):
                try:
                    result = await task
                    results.append(result)
                except Exception as e:
                    results.append({
                        'status': 'error',
                        'filename': files_data[i]['filename'],
                        'error': str(e)
                    })
        
        # Perform component discovery after all files are processed
        discovery_result = await self.discovery.discover_all_components()
        
        # Calculate batch metrics
        successful_files = len([r for r in results if r.get('status') == 'success'])
        failed_files = len([r for r in results if r.get('status') == 'error'])
        total_components = sum(r.get('components_found', 0) for r in results if r.get('status') == 'success')
        total_fields = sum(r.get('fields_found', 0) for r in results if r.get('status') == 'success')
        
        return {
            'batch_results': {
                'total_files': len(files_data),
                'successful_files': successful_files,
                'failed_files': failed_files,
                'processing_strategy': strategy,
                'total_size_mb': round(total_size / 1024 / 1024, 2),
                'total_components_found': total_components,
                'total_fields_found': total_fields
            },
            'file_results': results,
            'system_discovery': discovery_result,
            'recommendations': self._generate_batch_recommendations(results, discovery_result)
        }
    
    def _generate_batch_recommendations(self, results: List[Dict[str, Any]], discovery_result: Dict[str, Any]) -> List[str]:
        """Generate recommendations based on batch processing results."""
        recommendations = []
        
        # File processing recommendations
        failed_count = len([r for r in results if r.get('status') == 'error'])
        if failed_count > 0:
            recommendations.append(f"Review {failed_count} failed files for parsing issues")
        
        chunked_count = len([r for r in results if r.get('processing_strategy') == 'chunked'])
        if chunked_count > 0:
            recommendations.append(f"{chunked_count} large files were processed using chunking - verify results")
        
        # System recommendations based on discovery
        metrics = discovery_result.get('metrics', {})
        
        missing_deps = metrics.get('missing_dependencies', 0)
        if missing_deps > 0:
            recommendations.append(f"Resolve {missing_deps} missing dependencies by uploading referenced components")
        
        if metrics.get('analysis_completion', 0) < 90:
            recommendations.append("Some components failed analysis - review error logs and retry processing")
        
        if metrics.get('system_health', {}).get('llm_enhancement_usage', 0) < 50:
            recommendations.append("Consider enabling LLM enhancement for better business purpose descriptions")
        
        # Performance recommendations
        large_files = len([r for r in results if r.get('file_size', 0) > 500000])
        if large_files > 0:
            recommendations.append(f"{large_files} large files detected - consider splitting for better performance")
        
        return recommendations

# Export enhanced classes
__all__ = [
    'FileProcessor',
    'ComponentDiscovery', 
    'ProcessingWorkflowManager'
]
