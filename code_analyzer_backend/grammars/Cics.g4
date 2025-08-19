grammar Cics;

cicsProgram : cicsCommand* EOF ;

cicsCommand : 'EXEC' 'CICS' commandType commandOptions? 'END-EXEC' ;

commandType : 'RECEIVE' | 'SEND' | 'READ' | 'WRITE' | 'START' | 'RETURN' | 'LINK' | 'XCTL' ;

commandOptions : option (',' option)* ;

option : keyword '(' value ')' ;

keyword : IDENTIFIER ;
value : IDENTIFIER | STRING | NUMBER ;

IDENTIFIER : [A-Z][A-Z0-9-]* ;
STRING : '\'' (~'\'' | '\'\'')* '\'' ;
NUMBER : [0-9]+ ;
WS : [ \t\r\n]+ -> skip ;