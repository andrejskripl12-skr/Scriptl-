grammar = r"""
start: statement*

?statement: _PRINT expression                                   -> print_stmt
          | _VAR CNAME _EQ expression                          -> var_decl_stmt
          | CNAME _LBRACKET expression _RBRACKET _EQ expression -> index_assign_stmt
          | CNAME _EQ expression                               -> assign_stmt
          | _FUNC CNAME _LPAREN arg_list? _RPAREN _COLON body  -> func_decl
          | _RETURN expression?                                -> return_stmt
          | _BREAK                                             -> break_stmt
          | _CONTINUE                                          -> continue_stmt
          | _IF condition _COLON body _ELSE _COLON body       -> if_else_stmt
          | _IF condition _COLON body                          -> if_stmt
          | _WHILE condition _COLON body                       -> while_stmt
          | _FOR CNAME _EQ expression _TO expression _COLON body -> for_stmt
          | CNAME _LPAREN expr_list? _RPAREN                   -> expr_call_stmt

body: _INDENT statement+ _DEDENT                                 -> block_body
    | statement                                                  -> single_body

arg_list: CNAME ("," CNAME)*
expr_list: expression ("," expression)*

?condition: condition _OR and_expr                               -> or_op
          | and_expr

?and_expr: and_expr _AND not_expr                                -> and_op
         | not_expr

?not_expr: _NOT not_expr                                         -> not_op
         | expression comp_op expression                         -> comp
         | expression                                            -> truthy_expr
         | _LPAREN condition _RPAREN                             -> paren_cond

?comp_op: LE | GE | EQ_OP | NE | LT | GT
LE: "<="
GE: ">="
EQ_OP: "=="
NE: "!="
LT: "<"
GT: ">"

?expression: expression "+" term -> add
           | expression "-" term -> sub
           | term

?term: term "**" factor -> pow
     | term "*" factor -> mul
     | term "/" factor -> div
     | term "%" factor -> mod
     | factor

?factor: NUMBER                                                -> number
       | ESCAPED_STRING                                        -> string
       | TRUE                                                  -> bool_true
       | FALSE                                                 -> bool_false
       | _LBRACKET expr_list? _RBRACKET                        -> list_literal
       | CNAME _LBRACKET expression _RBRACKET                  -> index_access
       | CNAME _LPAREN expr_list? _RPAREN                      -> func_call
       | "-" factor                                            -> neg
       | "+" factor                                            -> pos
       | _INPUT _LPAREN _RPAREN                                -> input_fn
       | _LPAREN expression _RPAREN
       | CNAME                                                 -> variable

TRUE: "true"
FALSE: "false"
_AND: "and"
_OR: "or"
_NOT: "no"
_VAR: "var"
_PRINT: "write"
_FUNC: "func"
_RETURN: "return"
_BREAK: "break"
_CONTINUE: "continue"
_IF: "if"
_ELSE: "else"
_WHILE: "as"
_FOR: "for"
_TO: "to"
_INPUT.2: "consol_write"
_EQ: "="
_COLON: ":"
_LPAREN: "("
_RPAREN: ")"
_LBRACKET: "["
_RBRACKET: "]"
_INDENT: "SCRIPTL_INDENT"
_DEDENT: "SCRIPTL_DEDENT"

COMMENT: /#[^\n]*/
%import common.CNAME
%import common.NUMBER
%import common.ESCAPED_STRING
%import common.WS
%ignore WS
%ignore COMMENT
"""