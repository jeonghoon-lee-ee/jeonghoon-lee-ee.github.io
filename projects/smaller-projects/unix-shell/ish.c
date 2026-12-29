/*
Jeonghoon Lee
Assignment 5

Initialize and handle signals
*/

#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#ifndef _DEFAULT_SOURCE
#define _DEFAULT_SOURCE
#endif

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <signal.h>
#include <unistd.h>
#include <time.h>
#include <fcntl.h>
#include <sys/wait.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/signal.h>
#include "execution.h"
#include "util.h"
#include "token.h"
#include "dynarray.h"
#include "lexsyn.h"

/*--------------------------------------------------------------------*/
/* ish.c                                                              */
/* Original Author: Bob Dondero                                       */
/* Modified by : Park Ilwoo                                           */
/* Illustrate lexical analysis using a deterministic finite state     */
/* automaton (DFA)                                                    */
/*--------------------------------------------------------------------*/

static void
shellHelper(const char *inLine) {
  DynArray_T oTokens;

  enum LexResult lexcheck;
  enum SyntaxResult syncheck;
  enum BuiltinType btype;

  oTokens = DynArray_new(0);
  if (oTokens == NULL) {
    errorPrint("Cannot allocate memory", FPRINTF);
    exit(EXIT_FAILURE);
  }


  lexcheck = lexLine(inLine, oTokens);
  switch (lexcheck) {
    case LEX_SUCCESS:
      if (DynArray_getLength(oTokens) == 0)
        return;

      /* dump lex result when DEBUG is set */
      dumpLex(oTokens);

      syncheck = syntaxCheck(oTokens);
      if (syncheck == SYN_SUCCESS) {
        btype = checkBuiltin(DynArray_get(oTokens, 0));
        execute(oTokens, btype);
      } 

      /* syntax error cases */
      else if (syncheck == SYN_FAIL_NOCMD)
        errorPrint("Missing command name", FPRINTF);
      else if (syncheck == SYN_FAIL_MULTREDOUT)
        errorPrint("Multiple redirection of standard out", FPRINTF);
      else if (syncheck == SYN_FAIL_NODESTOUT)
        errorPrint("Standard output redirection without file name", FPRINTF);
      else if (syncheck == SYN_FAIL_MULTREDIN)
        errorPrint("Multiple redirection of standard input", FPRINTF);
      else if (syncheck == SYN_FAIL_NODESTIN)
        errorPrint("Standard input redirection without file name", FPRINTF);
      else if (syncheck == SYN_FAIL_INVALIDBG)
        errorPrint("Invalid use of background", FPRINTF);
      break;

    case LEX_QERROR:
      errorPrint("Unmatched quote", FPRINTF);
      break;

    case LEX_NOMEM:
      errorPrint("Cannot allocate memory", FPRINTF);
      break;

    case LEX_LONG:
      errorPrint("Command is too large", FPRINTF);
      break;

    default:
      errorPrint("lexLine needs to be fixed", FPRINTF);
      exit(EXIT_FAILURE);
  }
}

static time_t a = 0;

static void
sigquit5(int sig) {
  time_t b;
  if(sig == SIGQUIT) {
    b = time(NULL);
    if (a==0) {
      a = b;
      printf("\nType Ctrl-\\ again within 5 seconds to exit.\n");
      fflush(stdout);
    }
    else {
      if(b-a <= 5) exit(EXIT_SUCCESS);
      else {
        a = b;
        printf("\nType Ctrl-\\ again within 5 seconds to exit.\n");
        fflush(stdout);
      }
    }
  }
}

int main(int argc, char *argv[]) {
  FILE* fp;
  sigset_t sigset;
  char acLine[MAX_LINE_SIZE + 2], path[MAX_LINE_SIZE], *dir;

  sigemptyset(&sigset);
  sigaddset(&sigset, SIGINT);
  sigaddset(&sigset, SIGALRM);
  sigaddset(&sigset, SIGQUIT);
  sigprocmask(SIG_UNBLOCK, &sigset, NULL);

  signal(SIGINT, SIG_IGN);
  signal(SIGQUIT, sigquit5);

  errorPrint(argv[0], SETUP);

  dir = getenv("HOME");

  if(dir) {
    chdir(dir);
    strcpy(path, dir);
    strcat(path, "/.ishrc");
    fp = fopen(path, "r");
  }

  if(fp) {
    while(fgets(acLine, MAX_LINE_SIZE, fp)) {
      printf("%% %s", acLine);
      fflush(stdout);
      shellHelper(acLine);
    }
    fclose(fp);
  }

  while (1) {
    fprintf(stdout, "%% ");
    fflush(stdout);
    if (fgets(acLine, MAX_LINE_SIZE, stdin) == NULL) {
      printf("\n");
      exit(EXIT_SUCCESS);
    }
    shellHelper(acLine);
  }

  return 0;
}

