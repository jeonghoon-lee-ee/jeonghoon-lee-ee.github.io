/*
Jeonghoon Lee
Assignment 5

Interpret built-in shell commands and execute them
*/
#define _GNU_SOURCE
#define _DEFAULT_SOURCE

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <assert.h>
#include <fcntl.h>
#include <unistd.h>
#include <signal.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <sys/signal.h>
#include "dynarray.h"
#include "lexsyn.h"
#include "token.h"
#include "util.h"

void
redin(char *fname) {
    int fd;
    fd = open(fname, O_RDONLY, 0600);
    if(fd < 0) {
        errorPrint("No such file or directory",FPRINTF);
        fflush(stdout);
        return;
    }
    close(0);
    dup(fd); 
    close(fd);
    return;
}

void
redout(char *fname) {
    int fd;
    fd = open(fname, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if(fd < 0) {
        errorPrint("No such file or directory",FPRINTF);
        fflush(stdout);
        return;
    }
    close(1);
    dup(fd); 
    close(fd);
    return;
}

void
execute(DynArray_T oTokens, enum BuiltinType btype) {
    int length = DynArray_getLength(oTokens);
    switch(btype) {
        case NORMAL:
            signal(SIGINT, SIG_IGN);
            int i = 0, rdin = FALSE, rdout = FALSE;
            struct Token *token;

            pid_t pid = fork();
            if(!pid) {
                signal(SIGINT, SIG_DFL);

                char *cmd[MAX_LINE_SIZE];
                while(i < length) {
                    token = DynArray_get(oTokens, i);
                    cmd[i] = token->pcValue;
                    if(token->eType == TOKEN_WORD) {
                        if(rdin) {redin(token->pcValue); rdin = FALSE;}
                        if(rdout) {redout(token->pcValue); rdout = FALSE;}
                    }
                    else if(token->eType == TOKEN_REDIN) rdin = TRUE;
                    else if(token->eType == TOKEN_REDOUT) rdout = TRUE;
                    i++;
                }
                cmd[length] = NULL; //execvp needs NULL after the last argument
                if(execvp(cmd[0], cmd) < 0) {
                    errorPrint(cmd[0], SETUP);
                    errorPrint("No such file or directory", FPRINTF);
                    exit(EXIT_FAILURE);
                    break;
                }
            }
            else if(pid < 0) {
                errorPrint(NULL, PERROR);
                fflush(stdout);
                break;
            }
            else if(pid) wait(NULL);
            break;

        case B_CD:
            if(length == 1) {
                int change = chdir(getenv("HOME"));
                if(change < 0) {errorPrint(NULL, PERROR); break;}
            }
            else if(length == 2) {
                struct Token *token 
                    = (struct Token*) DynArray_get(oTokens, 1);
                int change = chdir(token->pcValue);
                if(change < 0) {
                    errorPrint("No such file or directory", FPRINTF); 
                    fflush(stdout);
                    break;}
            }
            else {
                errorPrint("cd takes one parameter", FPRINTF);
                fflush(stdout);
                break;
            }
            break;
        
        case B_EXIT:
            if(length == 1) {
                printf("\n");
                DynArray_map(oTokens, freeToken, NULL);
                DynArray_free(oTokens);
                exit(EXIT_SUCCESS);
            }
            else errorPrint("exit does not take any parameters", FPRINTF);
            break;

        case B_SETENV:
            if(length == 2) {
                struct Token *token 
                    = (struct Token*) DynArray_get(oTokens, 1);
                int env = setenv(token->pcValue, "", 1);
                if(env<0) {errorPrint(NULL, PERROR); break;}
            }
            else if(length == 3) {
                struct Token *token 
                    = (struct Token*) DynArray_get(oTokens, 1);
                struct Token *token1
                    = (struct Token*) DynArray_get(oTokens, 2);
                int env = setenv(token->pcValue, token1->pcValue, 1);
                if(env<0) {errorPrint(NULL, PERROR); break;}
            }
            else errorPrint("setenv takes one or two parameters", FPRINTF);
            break;

        case B_USETENV:
            if(length == 2) {
                struct Token *token 
                    = (struct Token*) DynArray_get(oTokens, 1);
                int env = unsetenv(token->pcValue);
                if(env<0) {errorPrint(NULL, PERROR); break;}
            }
            else errorPrint("setenv takes one or two parameters", FPRINTF);
            break;

        default: break;
    }
}