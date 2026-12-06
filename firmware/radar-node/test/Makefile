# Host tests for the radar node's pure logic (no ESP-IDF needed): make -C test
CFLAGS = -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
SRC = test_sighting.c ../main/logic/sighting.c

test: $(SRC)
	$(CC) $(CFLAGS) -o test_sighting $(SRC)
	./test_sighting

clean:
	rm -rf test_sighting test_sighting.dSYM
.PHONY: test clean
