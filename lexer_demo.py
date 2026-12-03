"""Q4(b) - Show how CPython processes one real statement from models.py.

Stages: lexical analysis (tokens) -> syntax analysis (AST) -> bytecode (dis).
"""
import ast
import dis
import io
import tokenize

STATEMENT = "self._discount = round(self.subtotal() * rate, 2)"  # Order.apply_discount

print("=== [OUTPUT 8] Source statement ===")
print(STATEMENT)

print("\n=== [OUTPUT 9] Lexical analysis: tokens ===")
for tok in tokenize.generate_tokens(io.StringIO(STATEMENT).readline):
    if tok.type not in (tokenize.NEWLINE, tokenize.ENDMARKER):
        print(f"  {tokenize.tok_name[tok.exact_type]:<10} {tok.string!r}")

print("\n=== [OUTPUT 10] Syntax analysis: abstract syntax tree ===")
print(ast.dump(ast.parse(STATEMENT).body[0], indent=2))

print("\n=== [OUTPUT 11] Translation: CPython bytecode ===")
dis.dis(compile(STATEMENT, "<apply_discount>", "exec"))
