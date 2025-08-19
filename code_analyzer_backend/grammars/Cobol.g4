// grammars/Cobol.g4 - Fixed format COBOL grammar
grammar Cobol;

// Lexer rules for COBOL fixed format (columns 8-72)
@lexer::members {
    private boolean isInCobolArea(int column) {
        // Only allow tokens in columns 8-72 (COBOL A and B areas)
        return column >= 8 && column <= 72;
    }
    
    private boolean isCommentLine(String text) {
        // Check if line starts with comment indicator in column 7
        return text.length() > 6 && (text.charAt(6) == '*' || text.charAt(6) == '/' || text.charAt(6) == 'C');
    }
    
    private boolean isSequenceArea(int column) {
        // Columns 1-6 are sequence number area
        return column >= 1 && column <= 6;
    }
    
    private boolean isIndicatorArea(int column) {
        // Column 7 is indicator area
        return column == 7;
    }
}

// Parser rules
startRule
    : cobolProgram EOF
    ;

cobolProgram
    : (cobolLine)*
    ;

cobolLine
    : commentLine
    | codeLine
    | blankLine
    ;

commentLine
    : COMMENT_LINE
    ;

blankLine
    : NEWLINE
    ;

codeLine
    : sequenceNumber? indicator? (identificationDivision | dataDivision | procedureDivision | statement) DOT? NEWLINE?
    ;

sequenceNumber
    : SEQUENCE_NUMBER
    ;

indicator
    : CONTINUATION_INDICATOR
    | DEBUG_INDICATOR
    ;

// Division structure
identificationDivision
    : IDENTIFICATION DIVISION DOT
      programId
      (authorParagraph | installationParagraph | dateWrittenParagraph | securityParagraph)*
    ;

programId
    : PROGRAM_ID DOT programName DOT
    ;

programName
    : IDENTIFIER
    | STRING_LITERAL
    ;

dataDivision
    : DATA DIVISION DOT
      (fileSection | workingStorageSection | linkageSection | localStorageSection)*
    ;

fileSection
    : FILE SECTION DOT
      fileDescriptor*
    ;

workingStorageSection
    : WORKING_STORAGE SECTION DOT
      dataItem*
    ;

linkageSection
    : LINKAGE SECTION DOT
      dataItem*
    ;

localStorageSection
    : LOCAL_STORAGE SECTION DOT
      dataItem*
    ;

fileDescriptor
    : FD fileName DOT
      dataItem*
    ;

fileName
    : IDENTIFIER
    ;

// Data items with proper level handling
dataItem
    : levelNumber dataName (picClause | valueClause | occursClause | redefinesClause | usageClause)* DOT
    ;

levelNumber
    : LEVEL_NUMBER
    ;

dataName
    : IDENTIFIER
    | FILLER
    ;

picClause
    : (PIC | PICTURE) IS? pictureString
    ;

pictureString
    : PICTURE_STRING
    ;

valueClause
    : VALUE IS? literal
    ;

occursClause
    : OCCURS integerLiteral (TO integerLiteral)? TIMES?
      (DEPENDING ON IDENTIFIER)?
      (INDEXED BY indexName+)?
    ;

redefinesClause
    : REDEFINES IDENTIFIER
    ;

usageClause
    : (USAGE IS?)? usageType
    ;

usageType
    : BINARY
    | COMP
    | COMP_1
    | COMP_2
    | COMP_3
    | COMPUTATIONAL
    | DISPLAY
    | INDEX
    | PACKED_DECIMAL
    | POINTER
    ;

indexName
    : IDENTIFIER
    ;

// Procedure Division
procedureDivision
    : PROCEDURE DIVISION usingClause? DOT
      declaratives?
      paragraph*
    ;

usingClause
    : USING identifier+
    ;

declaratives
    : DECLARATIVES DOT
      declarativeSection*
      END DECLARATIVES DOT
    ;

declarativeSection
    : sectionName SECTION DOT
      useStatement DOT
      paragraph*
    ;

useStatement
    : USE (AFTER | BEFORE) STANDARD? (EXCEPTION | ERROR) PROCEDURE ON fileName
    | USE FOR DEBUGGING ON (ALL PROCEDURES | procedureName+)
    ;

sectionName
    : IDENTIFIER
    ;

paragraph
    : paragraphName DOT
      sentence*
    ;

paragraphName
    : IDENTIFIER
    ;

sentence
    : statement+ DOT
    ;

// COBOL statements
statement
    : acceptStatement
    | addStatement
    | alterStatement
    | callStatement
    | cancelStatement
    | closeStatement
    | computeStatement
    | continueStatement
    | deleteStatement
    | displayStatement
    | divideStatement
    | evaluateStatement
    | exitStatement
    | goStatement
    | ifStatement
    | initializeStatement
    | inspectStatement
    | invokeStatement
    | mergeStatement
    | moveStatement
    | multiplyStatement
    | openStatement
    | performStatement
    | readStatement
    | releaseStatement
    | returnStatement
    | rewriteStatement
    | searchStatement
    | setStatement
    | sortStatement
    | startStatement
    | stopStatement
    | stringStatement
    | subtractStatement
    | unstringStatement
    | writeStatement
    | copyStatement
    | replaceStatement
    | execStatement
    ;

// Key COBOL statements
moveStatement
    : MOVE (identifier | literal) TO identifier+
    ;

performStatement
    : PERFORM (paragraphName | inlinePerform)
    ;

inlinePerform
    : integerLiteral TIMES
    | UNTIL condition
    | VARYING identifier FROM (identifier | literal) BY (identifier | literal) UNTIL condition
    ;

ifStatement
    : IF condition
      THEN? statement+
      (ELSE statement+)?
      END_IF
    ;

callStatement
    : CALL (identifier | literal)
      (USING (BY? (REFERENCE | CONTENT | VALUE))? parameter+)?
      (RETURNING identifier)?
      (ON? (EXCEPTION | OVERFLOW) statement+)?
      (NOT ON? (EXCEPTION | OVERFLOW) statement+)?
    ;

acceptStatement
    : ACCEPT identifier (FROM (DATE | DAY | DAY_OF_WEEK | TIME))?
    ;

displayStatement
    : DISPLAY (identifier | literal)+ (UPON (CONSOLE | PRINTER | identifier))?
    ;

computeStatement
    : COMPUTE identifier+ (ROUNDED)? EQUAL arithmeticExpression
      (ON SIZE ERROR statement+)?
      (NOT ON SIZE ERROR statement+)?
    ;

addStatement
    : ADD (identifier | literal)+ TO identifier+ (ROUNDED)?
      (ON SIZE ERROR statement+)?
      (NOT ON SIZE ERROR statement+)?
    ;

subtractStatement
    : SUBTRACT (identifier | literal)+ FROM identifier+ (ROUNDED)?
      (ON SIZE ERROR statement+)?
      (NOT ON SIZE ERROR statement+)?
    ;

multiplyStatement
    : MULTIPLY (identifier | literal) BY identifier+ (ROUNDED)?
      (ON SIZE ERROR statement+)?
      (NOT ON SIZE ERROR statement+)?
    ;

divideStatement
    : DIVIDE (identifier | literal) (INTO | BY) identifier+ (ROUNDED)?
      (REMAINDER identifier)?
      (ON SIZE ERROR statement+)?
      (NOT ON SIZE ERROR statement+)?
    ;

openStatement
    : OPEN (INPUT | OUTPUT | I_O | EXTEND) fileName+
    ;

closeStatement
    : CLOSE fileName+
    ;

readStatement
    : READ fileName (INTO identifier)? (KEY IS identifier)?
      (AT END statement+)?
      (NOT AT END statement+)?
    ;

writeStatement
    : WRITE recordName (FROM identifier)?
      (BEFORE | AFTER)? ADVANCING? (identifier | integerLiteral)? (LINE | LINES)?
    ;

copyStatement
    : COPY copyBookName (IN | OF libraryName)? (REPLACING replacingClause)?
    ;

copyBookName
    : IDENTIFIER
    | STRING_LITERAL
    ;

libraryName
    : IDENTIFIER
    ;

replacingClause
    : copyOperand BY copyOperand (copyOperand BY copyOperand)*
    ;

copyOperand
    : identifier
    | literal
    | PSEUDO_TEXT
    ;

replaceStatement
    : REPLACE (replacingClause | OFF) DOT
    ;

execStatement
    : EXEC (SQL | CICS | identifier) execBody END_EXEC
    ;

execBody
    : (~END_EXEC)*
    ;

stopStatement
    : STOP RUN
    ;

exitStatement
    : EXIT (PROGRAM | METHOD | FUNCTION)?
    ;

goStatement
    : GO TO? paragraphName
    ;

continueStatement
    : CONTINUE
    ;

// Expressions and conditions
condition
    : simpleCondition (logicalOperator simpleCondition)*
    ;

simpleCondition
    : relationalCondition
    | classCondition
    | signCondition
    | NOT? condition
    | LPAREN condition RPAREN
    ;

relationalCondition
    : arithmeticExpression relationalOperator arithmeticExpression
    ;

classCondition
    : identifier IS NOT? (NUMERIC | ALPHABETIC | ALPHABETIC_LOWER | ALPHABETIC_UPPER)
    ;

signCondition
    : arithmeticExpression IS NOT? (POSITIVE | NEGATIVE | ZERO)
    ;

logicalOperator
    : AND | OR
    ;

relationalOperator
    : EQUAL | NOT_EQUAL | GREATER | LESS | GREATER_EQUAL | LESS_EQUAL
    ;

arithmeticExpression
    : term ((PLUS | MINUS) term)*
    ;

term
    : factor ((MULTIPLY | DIVIDE) factor)*
    ;

factor
    : (PLUS | MINUS)? primary
    ;

primary
    : identifier
    | literal
    | LPAREN arithmeticExpression RPAREN
    ;

parameter
    : identifier
    | literal
    ;

// Literals and identifiers
literal
    : numericLiteral
    | stringLiteral
    | figurativeConstant
    ;

numericLiteral
    : integerLiteral
    | decimalLiteral
    ;

integerLiteral
    : INTEGER_LITERAL
    ;

decimalLiteral
    : DECIMAL_LITERAL
    ;

stringLiteral
    : STRING_LITERAL
    ;

figurativeConstant
    : ZERO | ZEROS | ZEROES
    | SPACE | SPACES
    | HIGH_VALUE | HIGH_VALUES
    | LOW_VALUE | LOW_VALUES
    | QUOTE | QUOTES
    | ALL literal
    ;

identifier
    : qualifiedDataName
    | functionIdentifier
    ;

qualifiedDataName
    : dataName (OF | IN dataName)*
    ;

functionIdentifier
    : FUNCTION functionName (LPAREN argument (SEMICOLON argument)* RPAREN)?
    ;

functionName
    : IDENTIFIER
    ;

argument
    : identifier
    | literal
    ;

recordName
    : IDENTIFIER
    ;

// Author, Installation, etc. paragraphs
authorParagraph
    : AUTHOR DOT comment*
    ;

installationParagraph
    : INSTALLATION DOT comment*
    ;

dateWrittenParagraph
    : DATE_WRITTEN DOT comment*
    ;

securityParagraph
    : SECURITY DOT comment*
    ;

comment
    : IDENTIFIER | STRING_LITERAL | INTEGER_LITERAL
    ;

// Lexer rules with proper column handling
COMMENT_LINE
    : SEQUENCE_AREA? COMMENT_INDICATOR ~[\r\n]* -> channel(HIDDEN)
    ;

SEQUENCE_AREA
    : [0-9 ]{6}
    ;

COMMENT_INDICATOR
    : [*C/]
    ;

CONTINUATION_INDICATOR
    : '-'
    ;

DEBUG_INDICATOR
    : 'D'
    ;

// COBOL reserved words
IDENTIFICATION : I D E N T I F I C A T I O N ;
DIVISION : D I V I S I O N ;
PROGRAM_ID : P R O G R A M MINUS I D ;
AUTHOR : A U T H O R ;
INSTALLATION : I N S T A L L A T I O N ;
DATE_WRITTEN : D A T E MINUS W R I T T E N ;
SECURITY : S E C U R I T Y ;

DATA : D A T A ;
FILE : F I L E ;
WORKING_STORAGE : W O R K I N G MINUS S T O R A G E ;
LOCAL_STORAGE : L O C A L MINUS S T O R A G E ;
LINKAGE : L I N K A G E ;
SECTION : S E C T I O N ;

PROCEDURE : P R O C E D U R E ;
DECLARATIVES : D E C L A R A T I V E S ;
END : E N D ;

// Data description
FD : F D ;
SD : S D ;
RD : R D ;
CD : C D ;
LEVEL_NUMBER : ('01'|'02'|'03'|'04'|'05'|'06'|'07'|'08'|'09'|'10'|'11'|'12'|'13'|'14'|'15'|'16'|'17'|'18'|'19'|'20'|'21'|'22'|'23'|'24'|'25'|'26'|'27'|'28'|'29'|'30'|'31'|'32'|'33'|'34'|'35'|'36'|'37'|'38'|'39'|'40'|'41'|'42'|'43'|'44'|'45'|'46'|'47'|'48'|'49'|'66'|'77'|'88') ;

PIC : P I C ;
PICTURE : P I C T U R E ;
VALUE : V A L U E ;
OCCURS : O C C U R S ;
TIMES : T I M E S ;
DEPENDING : D E P E N D I N G ;
ON : O N ;
INDEXED : I N D E X E D ;
BY : B Y ;
REDEFINES : R E D E F I N E S ;
USAGE : U S A G E ;
FILLER : F I L L E R ;

// Usage types
BINARY : B I N A R Y ;
COMP : C O M P ;
COMP_1 : C O M P MINUS '1' ;
COMP_2 : C O M P MINUS '2' ;
COMP_3 : C O M P MINUS '3' ;
COMPUTATIONAL : C O M P U T A T I O N A L ;
DISPLAY : D I S P L A Y ;
INDEX : I N D E X ;
PACKED_DECIMAL : P A C K E D MINUS D E C I M A L ;
POINTER : P O I N T E R ;

// Statements
ACCEPT : A C C E P T ;
ADD : A D D ;
ALTER : A L T E R ;
CALL : C A L L ;
CANCEL : C A N C E L ;
CLOSE : C L O S E ;
COMPUTE : C O M P U T E ;
CONTINUE : C O N T I N U E ;
COPY : C O P Y ;
DELETE : D E L E T E ;
DIVIDE : D I V I D E ;
EVALUATE : E V A L U A T E ;
EXEC : E X E C ;
EXIT : E X I T ;
GO : G O ;
GOBACK : G O B A C K ;
IF : I F ;
INITIALIZE : I N I T I A L I Z E ;
INSPECT : I N S P E C T ;
INVOKE : I N V O K E ;
MERGE : M E R G E ;
MOVE : M O V E ;
MULTIPLY : M U L T I P L Y ;
OPEN : O P E N ;
PERFORM : P E R F O R M ;
READ : R E A D ;
RELEASE : R E L E A S E ;
REPLACE : R E P L A C E ;
RETURN : R E T U R N ;
REWRITE : R E W R I T E ;
SEARCH : S E A R C H ;
SET : S E T ;
SORT : S O R T ;
START : S T A R T ;
STOP : S T O P ;
STRING : S T R I N G ;
SUBTRACT : S U B T R A C T ;
UNSTRING : U N S T R I N G ;
USE : U S E ;
WRITE : W R I T E ;

// Statement modifiers
TO : T O ;
FROM : F R O M ;
INTO : I N T O ;
GIVING : G I V I N G ;
USING : U S I N G ;
RETURNING : R E T U R N I N G ;
VARYING : V A R Y I N G ;
UNTIL : U N T I L ;
WHEN : W H E N ;
WITH : W I T H ;
THEN : T H E N ;
ELSE : E L S E ;
END_IF : E N D MINUS I F ;
ROUNDED : R O U N D E D ;
REMAINDER : R E M A I N D E R ;
ADVANCING : A D V A N C I N G ;
BEFORE : B E F O R E ;
AFTER : A F T E R ;

// File operations
INPUT : I N P U T ;
OUTPUT : O U T P U T ;
I_O : I MINUS O ;
EXTEND : E X T E N D ;
AT : A T ;
KEY : K E Y ;
RECORD : R E C O R D ;
LINE : L I N E ;
LINES : L I N E S ;
PAGE : P A G E ;
PAGES : P A G E S ;

// Conditions and operators
EQUAL : '=' | E Q U A L | E Q ;
NOT_EQUAL : '<>' | N O T SPACE E Q U A L ;
GREATER : '>' | G R E A T E R ;
LESS : '<' | L E S S ;
GREATER_EQUAL : '>=' | G R E A T E R SPACE E Q U A L ;
LESS_EQUAL : '<=' | L E S S SPACE E Q U A L ;
AND : A N D ;
OR : O R ;
NOT : N O T ;

// Arithmetic operators
PLUS : '+' ;
MINUS : '-' ;
MULTIPLY : '*' ;
DIVIDE : '/' ;
POWER : '**' ;

// Special registers and functions
DATE : D A T E ;
DAY : D A Y ;
DAY_OF_WEEK : D A Y MINUS O F MINUS W E E K ;
TIME : T I M E ;
FUNCTION : F U N C T I O N ;

// Class conditions
NUMERIC : N U M E R I C ;
ALPHABETIC : A L P H A B E T I C ;
ALPHABETIC_LOWER : A L P H A B E T I C MINUS L O W E R ;
ALPHABETIC_UPPER : A L P H A B E T I C MINUS U P P E R ;

// Sign conditions
POSITIVE : P O S I T I V E ;
NEGATIVE : N E G A T I V E ;
ZERO : Z E R O ;

// Figurative constants
ZEROS : Z E R O S ;
ZEROES : Z E R O E S ;
SPACE : S P A C E ;
SPACES : S P A C E S ;
HIGH_VALUE : H I G H MINUS V A L U E ;
HIGH_VALUES : H I G H MINUS V A L U E S ;
LOW_VALUE : L O W MINUS V A L U E ;
LOW_VALUES : L O W MINUS V A L U E S ;
QUOTE : Q U O T E ;
QUOTES : Q U O T E S ;
ALL : A L L ;

// Error handling
EXCEPTION : E X C E P T I O N ;
ERROR : E R R O R ;
OVERFLOW : O V E R F L O W ;
SIZE : S I Z E ;
STANDARD : S T A N D A R D ;
DEBUGGING : D E B U G G I N G ;
PROCEDURES : P R O C E D U R E S ;

// Special keywords
IS : I S ;
ARE : A R E ;
IN : I N ;
OF : O F ;
THROUGH : T H R O U G H ;
THRU : T H R U ;
REPLACING : R E P L A C I N G ;
OFF : O F F ;
RUN : R U N ;
PROGRAM : P R O G R A M ;
METHOD : M E T H O D ;
CONSOLE : C O N S O L E ;
PRINTER : P R I N T E R ;
UPON : U P O N ;
REFERENCE : R E F E R E N C E ;
CONTENT : C O N T E N T ;
SQL : S Q L ;
CICS : C I C S ;
END_EXEC : E N D MINUS E X E C ;

// Punctuation
DOT : '.' ;
COMMA : ',' ;
SEMICOLON : ';' ;
LPAREN : '(' ;
RPAREN : ')' ;

// Picture strings - handle complex PIC clauses
PICTURE_STRING 
    : PIC_CHAR+ 
    | PIC_CHAR* '(' [0-9]+ ')' PIC_CHAR*
    ;

fragment PIC_CHAR 
    : 'X' | 'A' | '9' | 'S' | 'V' | 'P' | 'Z' | '0' | 'B' | '/' | ',' | '.' | '+' | '-' | 'CR' | 'DB'
    ;

// Literals
STRING_LITERAL 
    : '\'' ( ~'\'' | '\'\'' )* '\''
    | '"' ( ~'"' | '""' )* '"'
    ;

INTEGER_LITERAL 
    : [+-]? [0-9]+
    ;

DECIMAL_LITERAL 
    : [+-]? [0-9]* '.' [0-9]+
    ;

// Pseudo-text for COPY REPLACING
PSEUDO_TEXT 
    : '==' ( ~'=' | '=' ~'=' )* '=='
    ;

// Identifiers - COBOL naming rules
IDENTIFIER 
    : [A-Za-z] [A-Za-z0-9-]* 
    {
        // Ensure identifier doesn't end with hyphen
        getText().charAt(getText().length()-1) != '-'
    }?
    ;

// Whitespace and newlines
WS 
    : [ \t]+ -> skip 
    ;

NEWLINE 
    : [\r\n]+ 
    ;

// Fragment rules for case-insensitive keywords
fragment A : [aA] ;
fragment B : [bB] ;
fragment C : [cC] ;
fragment D : [dD] ;
fragment E : [eE] ;
fragment F : [fF] ;
fragment G : [gG] ;
fragment H : [hH] ;
fragment I : [iI] ;
fragment J : [jJ] ;
fragment K : [kK] ;
fragment L : [lL] ;
fragment M : [mM] ;
fragment N : [nN] ;
fragment O : [oO] ;
fragment P : [pP] ;
fragment Q : [qQ] ;
fragment R : [rR] ;
fragment S : [sS] ;
fragment T : [tT] ;
fragment U : [uU] ;
fragment V : [vV] ;
fragment W : [wW] ;
fragment X : [xX] ;
fragment Y : [yY] ;
fragment Z : [zZ] ;