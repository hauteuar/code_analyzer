grammar Mq;

mqProgram : mqCall* EOF ;

mqCall : 'CALL' '\'' mqFunction '\'' 'USING' parameterList ;

mqFunction : 'MQCONN' | 'MQDISC' | 'MQOPEN' | 'MQCLOSE' | 'MQGET' | 'MQPUT' ;

parameterList : parameter (',' parameter)* ;

parameter : IDENTIFIER | STRING | NUMBER ;

IDENTIFIER : [A-Z][A-Z0-9-]* ;
STRING : '\'' (~'\'' | '\'\'')* '\'' ;
NUMBER : [0-9]+ ;
WS : [ \t\r\n]+ -> skip ;