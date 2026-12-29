/*
Jeonghoon Lee
Assignment 3
*/
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "customer_manager.h"
#define _GNU_SOURCE 1

#define UNIT_ARRAY_SIZE 1024

struct UserInfo {
  char *name;                // customer name
  char *id;                  // customer id
  int purchase;              // purchase amount (> 0)
};

struct DB {
  struct UserInfo *pArray;   // pointer to the array
  int curArrSize;            // current array size (max # of elements)
  int numItems;              // # of stored items, needed to determine
			     // # whether the array should be expanded
			     // # or not
}; //d -> pArray[struct: UserInfo]

/*
Allocating memory block for DB_T
Input: void
Output: Pointer to the memory block for DB_T
*/
DB_T
CreateCustomerDB(void)
{
  DB_T d;
  
  d = (DB_T) calloc(1, sizeof(struct DB));
  if (d == NULL) {
    fprintf(stderr, "Can't allocate a memory for DB_T\n");
    return NULL;
  }
  d->curArrSize = UNIT_ARRAY_SIZE; // start with 1024 elements
  d->pArray = (struct UserInfo *)calloc(d->curArrSize,
               sizeof(struct UserInfo));
  if (d->pArray == NULL) {
    fprintf(stderr, "Can't allocate a memory for array of size %d\n",
	    d->curArrSize);   
    free(d);
    return NULL;
  }
  return d;
  return NULL;
}
/*
Free all memory occupied by DB_T
Input: pointer to the DB_T
Output: void
*/
void
DestroyCustomerDB(DB_T d)
{
  if(!d) return;

  for(int i=0; i < d->numItems; i++){
    free(d -> pArray[i].name);
    free(d -> pArray[i].id);
    d -> pArray[i].purchase = 0;
  }
  free(d -> pArray);
  free(d);
}
/*
Registers new user with customer information
Input:
  DB_T d : pointer to the DB_T object
  const char *id : id of new user
  const char *name : name of new user
  const int purchase : purchase amount of user
Output: return 0 if success, otherwise return -1
*/
int
RegisterCustomer(DB_T d, const char *id,
		 const char *name, const int purchase)
{
  if(!d || !id || !name || purchase <= 0 ) return -1;
  if(GetPurchaseByID(d,id) != -1 || GetPurchaseByName(d,name) != -1) return -1;
  if(d -> numItems >= d -> curArrSize) {
    d -> curArrSize *= 2;
    d -> pArray = (struct UserInfo*) realloc(d->pArray, sizeof(struct UserInfo) * d->curArrSize);
    if(!(d -> pArray)) return -1;
  }
  /* Before registering, check if any above conditions(NULL, existing value, insufficient array size)
  apply to given inputs */
  d -> pArray[d->numItems].id = strdup(id);
  if(!(d -> pArray[d->numItems].id)) return -1;
  d -> pArray[d->numItems].name = strdup(name);
  if(!(d -> pArray[d->numItems].name)) {
    free(d -> pArray[d->numItems].id);
    d -> pArray[d->numItems].id = NULL;
    return -1;
  }//Register id, name and free them if memory allocation fails
  d -> pArray[d->numItems].purchase = purchase;
  d -> numItems++;
  return 0;
}
/*
Unregister a user in d whose ID is id
Input:
  DB_T d : pointer to the DB
  const char *id : id of user to be unregistered
Output: return 0 if success, otherwise return -1
*/
int
UnregisterCustomerByID(DB_T d, const char *id)
{
  if(!d || !id || GetPurchaseByID(d,id) == -1) return -1;

  for(int i=0; i < d->numItems; i++){
    if(!(d->pArray[i].name) || !(d->pArray[i].id)) continue;
    //continue even though it hits a null pointer
    else if(strcmp(id , d->pArray[i].id) == 0){
      free(d -> pArray[i].name);
      d -> pArray[i].name = NULL;
      free(d -> pArray[i].id);
      d -> pArray[i].id = NULL;
      d -> pArray[i].purchase = 0;
      return 0;
    }//when user is found, free its memory and set to NULL
  }
  return -1;
}
/*
Unregister a user in d whose name is name
Input:
  DB_T d : pointer to the DB
  const char *name : name of user to be unregistered
Output: return 0 if success, otherwise return -1
*/
int
UnregisterCustomerByName(DB_T d, const char *name)
{
  if(!d || !name) return -1;
  if(GetPurchaseByName(d,name) == -1) return -1;

  for(int i=0; i < d->numItems; i++){
    if(!(d->pArray[i].name) || !(d->pArray[i].id)) continue;
    else if(strcmp(name , d->pArray[i].name) == 0){
      free(d -> pArray[i].name);
      d -> pArray[i].name = NULL;
      free(d -> pArray[i].id);
      d -> pArray[i].id = NULL;
      d -> pArray[i].purchase = 0;
      return 0;
    }
  }
  return -1;
}
/*
Search for purchase amount of customer whose ID is id
Input:
  DB_T d : pointer to the DB
  const char *id : id of the user whose purchase is to be searched
Output: return purchase amount if success, otherwise return -1
*/
int
GetPurchaseByID(DB_T d, const char* id)
{
  if(!d || !id) return -1;

  for(int i=0; i < d->numItems; i++){
    if(!(d->pArray[i].name) || !(d->pArray[i].id)) continue;
    else if(strcmp(id , d->pArray[i].id) == 0){
      return d->pArray[i].purchase;
    }
  }
  return -1;
}
/*
Search for purchase amount of customer whose name is name
Input:
  DB_T d : pointer to the DB
  const char *name : name of the user whose purchase is to be searched
Output: return purchase amount if success, otherwise return -1
*/
int
GetPurchaseByName(DB_T d, const char* name)
{
  if(!d || !name) return -1;

  for(int i=0; i < d->numItems; i++){
    if(!(d->pArray[i].name) || !(d->pArray[i].id)) continue;
    else if(strcmp(name , d->pArray[i].name) == 0){
      return d->pArray[i].purchase;
    }
  }
  return -1;
}
/*
Caculate the sum of numbers returned by fp by calling fp for each user
Input:
  DB_T d : pointer to the DB
  FUNCPTR_T fp : pointer to the function
Output: return sum of the numbers returned by fp if success, otherwise return -1
*/
int
GetSumCustomerPurchase(DB_T d, FUNCPTR_T fp)
{
  if(!d || !fp) return -1;

  int sum = 0;
  for(int i=0; i < d->numItems; i++){
    if(d->pArray[i].id && d->pArray[i].name){
      sum += fp(d->pArray[i].id, d->pArray[i].name, d->pArray[i].purchase);
    }
  }
  return sum;
  return -1;
}