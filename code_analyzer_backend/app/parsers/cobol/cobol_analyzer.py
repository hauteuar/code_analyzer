# app/parsers/cobol/cobol_analyzer.py
import re
import logging
from typing import List, Dict, Any, Optional, Tuple
from antlr4 import *
from app.parsers.cobol.CobolParser import CobolParser
from app.parsers.cobol.CobolListener import CobolListener

logger = logging.getLogger(__name__)

class CobolPreprocessor:
    """Preprocessor to handle COBOL fixed-format before parsing."""
    
    def __init__(self):
        self.sequence_area = slice(0, 6)      # Columns 1-6: Sequence numbers
        self.indicator_area = 6               # Column 7: Indicator area
        self.a_area = slice(7, 11)           # Columns 8-11: Area A
        self.b_area = slice(11, 72)          # Columns 12-72: Area B
        self.identification_area = slice(72, 80)  # Columns 73-80: Identification
        
    def preprocess_cobol_source(self, source_lines: List[str]) -> Tuple[List[str], Dict[int, Dict[str, Any]]]:
        """
        Preprocess COBOL source to handle fixed format.
        Returns processed lines and metadata about original format.
        """
        processed_lines = []
        line_metadata = {}
        
        for line_num, original_line in enumerate(source_lines, 1):
            try:
                # Handle short lines
                if len(original_line) < 72:
                    original_line = original_line.ljust(72)
                
                # Extract areas
                sequence_num = original_line[self.sequence_area].strip()
                indicator = original_line[self.indicator_area] if len(original_line) > 6 else ' '
                a_area_content = original_line[self.a_area].rstrip() if len(original_line) > 7 else ''
                b_area_content = original_line[self.b_area].rstrip() if len(original_line) > 11 else ''
                
                # Store metadata
                line_metadata[line_num] = {
                    'sequence_number': sequence_num,
                    'indicator': indicator,
                    'original_line': original_line,
                    'is_comment': self._is_comment_line(indicator),
                    'is_continuation': self._is_continuation_line(indicator),
                    'is_debug': self._is_debug_line(indicator),
                    'a_area': a_area_content,
                    'b_area': b_area_content
                }
                
                # Process the line
                processed_line = self._process_line(indicator, a_area_content, b_area_content, line_num)
                
                if processed_line is not None:
                    processed_lines.append(processed_line)
                    
            except Exception as e:
                logger.warning(f"Error processing line {line_num}: {e}")
                # Include as comment to preserve line numbers
                processed_lines.append(f"*> ERROR PROCESSING LINE {line_num}: {original_line.strip()}")
        
        return processed_lines, line_metadata
    
    def _is_comment_line(self, indicator: str) -> bool:
        """Check if line is a comment."""
        return indicator in ['*', '/', 'C', 'c']
    
    def _is_continuation_line(self, indicator: str) -> bool:
        """Check if line is a continuation."""
        return indicator == '-'
    
    def _is_debug_line(self, indicator: str) -> bool:
        """Check if line is for debugging."""
        return indicator in ['D', 'd']
    
    def _process_line(self, indicator: str, a_area: str, b_area: str, line_num: int) -> Optional[str]:
        """Process a single COBOL line according to format rules."""
        
        # Handle comment lines
        if self._is_comment_line(indicator):
            comment_text = (a_area + b_area).strip()
            return f"*> {comment_text}" if comment_text else None
        
        # Handle debug lines (treat as comments for now)
        if self._is_debug_line(indicator):
            debug_text = (a_area + b_area).strip()
            return f"*> DEBUG: {debug_text}" if debug_text else None
        
        # Handle continuation lines
        if self._is_continuation_line(indicator):
            # Continuation lines should be handled by combining with previous line
            # For now, just return the B-area content
            return b_area.strip() if b_area.strip() else None
        
        # Handle normal code lines
        code_content = ""
        
        # Area A content (divisions, sections, paragraphs, level 01-49)
        if a_area.strip():
            code_content = a_area.strip()
            
            # Add B-area content if present
            if b_area.strip():
                code_content += " " + b_area.strip()
        else:
            # Only B-area content (continuation of previous line elements)
            if b_area.strip():
                code_content = b_area.strip()
        
        return code_content if code_content else None
    
    def reconstruct_original_line(self, line_num: int, metadata: Dict[int, Dict[str, Any]]) -> str:
        """Reconstruct original line format from metadata."""
        if line_num not in metadata:
            return ""
        
        line_data = metadata[line_num]
        return line_data.get('original_line', '')

class EnhancedCobolAnalyzer(CobolListener):
    """Enhanced COBOL analyzer with proper column handling and chunking support."""
    
    def __init__(self):
        self.components = []
        self.fields = []
        self.dependencies = []
        self.current_component = None
        self.current_section = None
        self.current_division = None
        self.line_metadata = {}
        self.preprocessor = CobolPreprocessor()
        self.continuation_buffer = ""
        self.field_hierarchy = {}  # Track field parent-child relationships
        
    def analyze_cobol_source(self, source_content: str, filename: str) -> Dict[str, Any]:
        """
        Main analysis method with preprocessing and chunking support.
        """
        try:
            # Split into lines and preprocess
            original_lines = source_content.split('\n')
            processed_lines, self.line_metadata = self.preprocessor.preprocess_cobol_source(original_lines)
            
            # Join processed lines for parsing
            processed_content = '\n'.join(processed_lines)
            
            # Handle large files by chunking if necessary
            if len(processed_content) > 100000:  # 100KB threshold
                logger.info(f"Large COBOL file detected, using chunked analysis for {filename}")
                return self._analyze_large_file_chunked(processed_content, filename)
            else:
                return self._analyze_standard_file(processed_content, filename)
                
        except Exception as e:
            logger.error(f"COBOL analysis failed for {filename}: {e}")
            return {
                'error': str(e),
                'filename': filename,
                'components': [],
                'fields': [],
                'dependencies': [],
                'analysis_metadata': {
                    'error_occurred': True,
                    'preprocessing_completed': bool(self.line_metadata)
                }
            }
    
    def _analyze_standard_file(self, content: str, filename: str) -> Dict[str, Any]:
        """Analyze standard-sized COBOL file."""
        try:
            # Parse with ANTLR
            input_stream = InputStream(content)
            lexer = CobolLexer(input_stream)
            stream = CommonTokenStream(lexer)
            parser = CobolParser(stream)
            
            # Parse starting from startRule
            tree = parser.startRule()
            
            # Walk the parse tree
            walker = ParseTreeWalker()
            walker.walk(self, tree)
            
            # Post-process results
            self._post_process_analysis()
            
            return self._build_analysis_result(filename, content)
            
        except Exception as e:
            logger.error(f"Standard COBOL parsing failed: {e}")
            # Fallback to pattern-based analysis
            return self._fallback_pattern_analysis(content, filename)
    
    def _analyze_large_file_chunked(self, content: str, filename: str) -> Dict[str, Any]:
        """Analyze large COBOL file in chunks."""
        try:
            # Split content into logical chunks (by divisions/sections)
            chunks = self._split_into_logical_chunks(content)
            
            logger.info(f"Split large file into {len(chunks)} chunks")
            
            # Analyze each chunk
            for i, chunk in enumerate(chunks):
                try:
                    input_stream = InputStream(chunk['content'])
                    lexer = CobolLexer(input_stream)
                    stream = CommonTokenStream(lexer)
                    parser = CobolParser(stream)
                    
                    # Parse appropriate rule based on chunk type
                    if chunk['type'] == 'identification':
                        tree = parser.identificationDivision()
                    elif chunk['type'] == 'data':
                        tree = parser.dataDivision()
                    elif chunk['type'] == 'procedure':
                        tree = parser.procedureDivision()
                    else:
                        tree = parser.startRule()
                    
                    # Walk the tree
                    walker = ParseTreeWalker()
                    walker.walk(self, tree)
                    
                except Exception as e:
                    logger.warning(f"Error processing chunk {i}: {e}")
                    # Use pattern-based fallback for this chunk
                    self._pattern_analyze_chunk(chunk['content'], chunk['start_line'])
            
            # Post-process combined results
            self._post_process_analysis()
            
            return self._build_analysis_result(filename, content, chunked=True)
            
        except Exception as e:
            logger.error(f"Chunked COBOL analysis failed: {e}")
            return self._fallback_pattern_analysis(content, filename)
    
    def _split_into_logical_chunks(self, content: str) -> List[Dict[str, Any]]:
        """Split COBOL content into logical chunks by divisions."""
        chunks = []
        lines = content.split('\n')
        current_chunk = []
        current_type = 'unknown'
        start_line = 0
        
        division_patterns = [
            (r'IDENTIFICATION\s+DIVISION', 'identification'),
            (r'DATA\s+DIVISION', 'data'),
            (r'PROCEDURE\s+DIVISION', 'procedure')
        ]
        
        for line_num, line in enumerate(lines):
            line_upper = line.upper().strip()
            
            # Check for division start
            new_type = None
            for pattern, div_type in division_patterns:
                if re.search(pattern, line_upper):
                    new_type = div_type
                    break
            
            if new_type and current_chunk:
                # Save current chunk
                chunks.append({
                    'type': current_type,
                    'content': '\n'.join(current_chunk),
                    'start_line': start_line,
                    'end_line': line_num - 1,
                    'line_count': len(current_chunk)
                })
                
                # Start new chunk
                current_chunk = [line]
                current_type = new_type
                start_line = line_num
            else:
                current_chunk.append(line)
                if new_type:
                    current_type = new_type
                    start_line = line_num
        
        # Add final chunk
        if current_chunk:
            chunks.append({
                'type': current_type,
                'content': '\n'.join(current_chunk),
                'start_line': start_line,
                'end_line': len(lines) - 1,
                'line_count': len(current_chunk)
            })
        
        return chunks
    
    def _fallback_pattern_analysis(self, content: str, filename: str) -> Dict[str, Any]:
        """Fallback pattern-based analysis when ANTLR parsing fails."""
        logger.info("Using fallback pattern-based analysis")
        
        try:
            lines = content.split('\n')
            
            # Extract program ID
            program_name = self._extract_program_id_pattern(lines)
            if program_name:
                self.components.append({
                    'name': program_name,
                    'type': 'program',
                    'business_purpose': self._generate_business_purpose(program_name),
                    'line_number': self._find_program_id_line(lines),
                    'status': 'analyzed'
                })
                self.current_component = self.components[-1]
            
            # Extract fields using patterns
            self._extract_fields_pattern(lines)
            
            # Extract dependencies using patterns
            self._extract_dependencies_pattern(lines)
            
            return self._build_analysis_result(filename, content, fallback=True)
            
        except Exception as e:
            logger.error(f"Fallback analysis failed: {e}")
            return {
                'error': f"Complete analysis failure: {str(e)}",
                'filename': filename,
                'components': [],
                'fields': [],
                'dependencies': []
            }
    
    def _extract_program_id_pattern(self, lines: List[str]) -> Optional[str]:
        """Extract program ID using regex pattern."""
        for line in lines:
            line_clean = line.strip().upper()
            match = re.search(r'PROGRAM-ID\s*\.\s*([A-Z0-9-]+)', line_clean)
            if match:
                return match.group(1)
        return None