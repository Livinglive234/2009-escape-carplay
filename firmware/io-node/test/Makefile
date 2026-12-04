# Host tests for the pure logic (no ESP-IDF needed): make -C test
CFLAGS = -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
SRC = test_logic.c ../main/logic/jsonl.c ../main/logic/wheel.c ../main/logic/node.c

test: $(SRC)
	$(CC) $(CFLAGS) -o test_logic $(SRC) -lm
	./test_logic

clean:
	rm -f test_logic
	rm -rf test_logic.dSYM
.PHONY: test clean
