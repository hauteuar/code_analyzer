// Simplified ANTLR4 grammar for IBM JCL (starter grammar)
// This grammar recognizes JOB cards, EXEC statements and DD dataset
// declarations. It is intentionally small and meant as a starting point.

grammar Jcl;

jcl_script: jcl_statement* EOF;

jcl_statement
	: job_card NL
	| exec_stmt NL
	| dd_stmt NL
	| comment NL
	| NL
	;

job_card: '//' WS* IDENT WS+ 'JOB' WS+ job_params?;

exec_stmt: '//' WS* IDENT WS* '=' WS* 'EXEC' WS+ exec_params?;

dd_stmt: '//' WS* IDENT WS* 'DD' WS* '('? dd_params? ')' ?;

job_params: (~[\r\n])+ ;
exec_params: (~[\r\n])+ ;
dd_params: (~[\r\n])+ ;

comment: ('/*' ~[\r\n]* '*/') | ('//' ~[\r\n]*);

IDENT: [A-Za-z0-9\$\-]+;

WS: [ \t]+ -> skip;
NL: ('\r'? '\n') -> skip;

