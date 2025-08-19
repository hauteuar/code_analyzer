grammar Xml;

document : element EOF ;

element : '<' Name attribute* '>' content '<' '/' Name '>'
        | '<' Name attribute* '/>'
        ;

attribute : Name '=' STRING ;

content : (element | TEXT)* ;

Name : [a-zA-Z_][a-zA-Z0-9_-]* ;
STRING : '"' (~[<"])* '"' | '\'' (~[<'])* '\'' ;
TEXT : (~[<>])+ ;
WS : [ \t\r\n]+ -> skip ;