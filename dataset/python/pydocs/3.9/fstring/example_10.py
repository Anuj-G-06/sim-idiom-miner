x = 10
y = "hi"
"a" "b" f"{x}" "{c}" f"str<{y:^4}>" "d" "e"

"ab10{c}str< hi >de"

"ab" + format(x) + "{c}" + "str<" + format(y, "^4") + ">de"
