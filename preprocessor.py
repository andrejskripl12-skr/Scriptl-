import re

def remove_comments(line):
    """Удаляет комментарии, но не трогает # внутри строк."""
    in_string = False
    escape_next = False
    result = []
    for char in line:
        if escape_next:
            result.append(char)
            escape_next = False
            continue
        if char == '\\':
            result.append(char)
            escape_next = True
            continue
        if char == '"':
            in_string = not in_string
            result.append(char)
            continue
        if char == '#' and not in_string:
            break
        result.append(char)
    return ''.join(result)

def preprocess_indentation(code):
    """Преобразует отступы в специальные маркеры _INDENT и _DEDENT."""
    lines = code.split('\n')
    result = []
    indent_stack = [0]
    
    for line_num, line in enumerate(lines, 1):
        code_part = remove_comments(line)
        stripped = code_part.lstrip()
        
        if not stripped:
            result.append(line)
            continue
            
        normalized = line.replace('\t', '    ')
        indent = len(normalized) - len(normalized.lstrip())
        current_indent = indent_stack[-1]
        
        if indent > current_indent:
            indent_stack.append(indent)
            result.append('__SCRIPTL_INDENT__\n' + line)
        elif indent < current_indent:
            dedents = 0
            while len(indent_stack) > 1 and indent_stack[-1] > indent:
                indent_stack.pop()
                dedents += 1
            if indent_stack[-1] != indent:
                raise IndentationError(
                    f"Строка {line_num}: некорректный уровень отступа. Ожидался отступ, кратный 4 пробелам.")
            result.append('\n'.join(['__SCRIPTL_DEDENT__'] * dedents) + '\n' + line)
        else:
            result.append(line)
            
    while len(indent_stack) > 1:
        indent_stack.pop()
        result.append('__SCRIPTL_DEDENT__')
        
    return '\n'.join(result)
