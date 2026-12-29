#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include "stack.h"

#define ALLOC_UNIT 64


/* 
   Stack structure definition: 
   - we define the structure here not to share its definition and
   implementation with the client. That is, the client does not need
   to know what elements stack_t has nor how its API is implemented.

*/
struct stacktype {
    stackitem_t *pitem;    // Array of stack items
    int max_items;         // Maximum capacity of stack
    int num_items;         // Current number of items in stack
};


// Initialize a new stack
// Returns pointer to the new stack or NULL if allocation fails.
stack_t stack_init(void) {
    stack_t st = malloc(sizeof(struct stacktype));
    if (!st) {
        fprintf(stderr, "Memory allocation failed\n");
        return NULL;
    }
    st->pitem = malloc(sizeof(stackitem_t) * ALLOC_UNIT);
    if (!st->pitem) {
        free(st);
        fprintf(stderr, "Memory allocation failed\n");
        return NULL;
    }

    st->max_items = ALLOC_UNIT;
    st->num_items = 0;
    return st;
}

// Release all memory associated with the stack
// 'st' is the stack to be released.
void stack_release(stack_t st) {
    assert(st);
    free(st->pitem);
    free(st);
}

// Check if the stack is empty
// 'st' is the stack to check.
// Returns 1 (true) if stack is empty, 0 (false) otherwise.
int stack_isempty(stack_t st) {
    assert(st);
    if(st->num_items == 0) return 1;
    else return 0;
}

// Retrieve the top item of the stack without removing it.
// 'st' is the stack from which to remove the item.
// Returns the removed item or NULL if stack is empty.
stackitem_t stack_top(stack_t st) {
    assert(st);
    if (stack_isempty(st)) return NULL;
    int top_item = st->num_items - 1;
    return st->pitem[top_item];
}

// Remove and return the top item of the stack.
// 'st' is the stack from which to remove the item.
// Returns the removed item or NULL if stack is empty.
stackitem_t stack_pop(stack_t st) {
    assert(st);
    if (stack_isempty(st)) return NULL;
    st->num_items = st->num_items - 1;
    stackitem_t result = st->pitem[st->num_items];
    return result;
}

// Push a new item onto the stack
// 'st' is the stack to which the item will be added.
// 'item' is the stack item to be added.
void stack_push(stack_t st, stackitem_t item) {
    assert(st);
    int current_index = st->num_items;
    st->pitem[current_index] = item;
    st->num_items = current_index + 1;
    /*
    if (st->num_items >= st->max_items) {
        int new_size = st->max_items + ALLOC_UNIT;
        stackitem_t *new_items = realloc(st->pitem, sizeof(stackitem_t) * new_size);
        if (!new_items) {
            fprintf(stderr, "Failed to expand stack memory\n");
            exit(EXIT_FAILURE);
        }
        st->pitem = new_items;
        st->max_items = new_size;
    }
    */

}
