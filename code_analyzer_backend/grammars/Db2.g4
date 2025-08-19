// Simplified ANTLR4 grammar for DB2 SQL (starter grammar)
// Recognizes basic CREATE TABLE, SELECT and INSERT statements to provide
// a starting point for extraction of table and column names.

grammar Db2;

sql_script: statement* EOF;

statement
	: create_table_stmt SEMI
	| select_stmt SEMI
	| insert_stmt SEMI
	| other_stmt SEMI
	;

create_table_stmt
	: CREATE WS+ TABLE WS+ table_name WS* '(' WS* column_def (WS* ',' WS* column_def)* WS* ')'
	;

column_def
	: column_name WS+ data_type (WS+ column_options)?
	;

select_stmt
	: SELECT WS+ select_list WS+ FROM WS+ table_name (WS+ WHERE WS+ expression)?
	;

insert_stmt
	: INSERT WS+ INTO WS+ table_name WS* '(' WS* column_name (WS* ',' WS* column_name)* WS* ')' WS+ VALUES WS* '(' WS* value (WS* ',' WS* value)* WS* ')'
	;

other_stmt: ~[;]+ ;

table_name: IDENT;
column_name: IDENT;
column_options: (~[,\)\r\n])+ ;

select_list: '*'
	| expression (WS* ',' WS* expression)*
	;

expression: (~[,;\r\n])+ ;

value: (~[,\)\r\n])+ ;

CREATE: 'CREATE';
TABLE: 'TABLE';
SELECT: 'SELECT';
FROM: 'FROM';
WHERE: 'WHERE';
INSERT: 'INSERT';
INTO: 'INTO';
VALUES: 'VALUES';
SEMI: ';';

IDENT: [A-Za-z_][A-Za-z0-9_\$]*;

WS: [ \t\r\n]+ -> skip;

