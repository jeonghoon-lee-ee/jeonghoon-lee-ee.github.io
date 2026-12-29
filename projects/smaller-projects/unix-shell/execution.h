/*
Jeonghoon Lee
Assignment 5
*/

#ifndef _EXECUTION_H_
#define _EXECUTION_H_

#include "dynarray.h"
#include "util.h"
#include "token.h"
#include "lexsyn.h"

void execute(DynArray_T oTokens, enum BuiltinType btype);
void redin(char *fname);
void redout(char *fname);

#endif