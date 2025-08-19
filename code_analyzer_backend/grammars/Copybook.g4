// Simplified ANTLR4 grammar for COBOL copybook data description entries
// This is an intentionally small, extensible starter grammar. It
// recognizes common copybook constructs: level numbers, names, PIC
// clauses, OCCURS and REDEFINES. Adjust and extend for your codebase.

grammar Copybook;

copybook: statement* EOF;

// A single copybook statement (data description or comment)
statement
	: dd_stmt NL?
	| COMMENT NL?
	;

dd_stmt
	: LEVEL WS+ NAME (WS+ REDEFINES WS+ NAME)? (WS+ PIC WS+ PIC_BODY)? (WS+ OCCURS WS+ NUMBER (WS+ TO WS+ NUMBER)?)? (WS+ VALUE WS+ VALUE_BODY)?
	;

// Lexer tokens
LEVEL: [0-9]{1,2};
NAME: [A-Za-z][A-Za-z0-9\-]*;

PIC: ('PIC'|'PICTURE');
PIC_BODY: [A-Za-z9V\(\)X\-\+\$]+;
OCCURS: 'OCCURS';
REDEFINES: 'REDEFINES';
VALUE: ('VALUE'|'V');
TO: 'TO';
NUMBER: [0-9]+;
VALUE_BODY: (~[\r\n])+;

COMMENT: ('*' ~[\r\n]*); // traditional COBOL comment (col 7 '*' or leading '*')

WS: [ \t]+ -> skip;
NL: ('\r'? '\n') -> skip;

// A small helper so grammars that import Copybook.g4 can be case-insensitive
fragment A: [Aa];

