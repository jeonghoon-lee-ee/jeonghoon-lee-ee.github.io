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

#define HASH_TABLE_SIZE 1024

struct UserInfo {
  char *name;                // customer name
  char *id;                  // customer id
  int purchase;              // purchase amount (> 0)
  struct UserInfo *nextNAME;
  struct UserInfo *nextID;
};

struct DB {
  struct UserInfo **HashNAME;   // pointer from hash table by name
  struct UserInfo **HashID;     // pointer from hash table by ID
  int curHashSize;            // current array size (max # of elements)
  int numItems;              // # of stored items, needed to determine
			     // # whether the array should be expanded
			     // # or not
}; //d -> Array: HashNAME/ID -> LL of struct: UserInfo

enum {HASH_MULTIPLIER = 65599};

static int hash_function(const char *pcKey, int iBucketCount)
{
  int i;
  unsigned int uiHash = 0U;
  for (i = 0; pcKey[i] != '\0'; i++)
    uiHash = uiHash * (unsigned int)HASH_MULTIPLIER
          + (unsigned int)pcKey[i];
  return (int)(uiHash % (unsigned int)iBucketCount);
}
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
  if (!d) {
    fprintf(stderr, "Can't allocate a memory for DB_T\n");
    return NULL;
  }
  d->curHashSize = HASH_TABLE_SIZE; // start with 1024 elements
  d->HashNAME = (struct UserInfo **)calloc(d->curHashSize,
               sizeof(struct UserInfo));
  if (!(d->HashNAME)) {
    fprintf(stderr, "Can't allocate a memory for array of size %d\n",
	    d->curHashSize);
    free(d);
    return NULL;
  }  
  d->HashID = (struct UserInfo **)calloc(d->curHashSize,
               sizeof(struct UserInfo));
  if (!(d->HashID)) {
    fprintf(stderr, "Can't allocate a memory for array of size %d\n",
	    d->curHashSize);
    free(d->HashNAME); 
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

  struct UserInfo *t;
  struct UserInfo *next;
  for(int i=0; i < d->curHashSize; i++){
    for(t = d->HashNAME[i]; t; t=next){
      //prevent deallocated memory access
      next = t->nextNAME;
      t->purchase = 0;
      free(t->name);
      t->name = NULL;
      free(t->id);
      t->id = NULL;
      free(t);
    }
  }
  free(d->HashNAME);
  free(d->HashID);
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

  struct UserInfo *User = (struct UserInfo*)malloc(sizeof(struct UserInfo));
  if(!User) return -1;
  int hash_id = hash_function(id,d->curHashSize);
  int hash_name = hash_function(name,d->curHashSize);

  User -> id = strdup(id);
  if(!User -> id) return -1;
  User -> name = strdup(name);
  if(!User -> name){
    free(User -> id);
    User -> id = NULL;
    return -1;
  }
  //after ensuring successful allocation, link to hash table
  User -> purchase = purchase;
  User -> nextID = d -> HashID[hash_id];
  d -> HashID[hash_id] = User;
  User -> nextNAME = d -> HashNAME[hash_name];
  d -> HashNAME[hash_name] = User;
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
  
  int h = hash_function(id, d->curHashSize);
  struct UserInfo *pcID, *prevID = d->HashID[h];
  const char *tempName, *first_id = d->HashID[h]->id;
  for(pcID = d->HashID[h]; pcID; prevID = pcID, pcID = pcID->nextID){
    if(pcID->id && !strcmp(pcID->id,id)){
      tempName = pcID->name; //store user's name for later use
      //case where given id is first node of HashID
      if(!strcmp(pcID->id,first_id)) d->HashID[h] = pcID->nextID;
      else prevID->nextID = pcID->nextID;
      free(pcID->id);
      pcID = NULL;
      free(pcID);
      break;
    }//free node of HashID after rearranging pointers
  }
  //remove user from hashNAME
  int i = hash_function(tempName, d->curHashSize);
  struct UserInfo *pcNAME, *prevNAME = d->HashNAME[i];
  const char *first_name = d->HashNAME[i]->name;
  for(pcNAME = d->HashNAME[i]; pcNAME; prevNAME = pcNAME, pcNAME = pcNAME->nextNAME){
    if(pcNAME->name && !strcmp(pcNAME->name,tempName)){
      if(!strcmp(pcNAME->name,first_name)) d->HashNAME[i] = pcNAME->nextNAME;
      else prevNAME->nextNAME = pcNAME->nextNAME;
      free(pcNAME->name);
      pcNAME = NULL;
      free(pcNAME);
      break;
    }//free node of HashNAME after rearranging pointers
  }

  d->numItems--;
  return 0;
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
{//similar to UnregisterCustomerByID, just opposite order
  if(!d || !name || GetPurchaseByName(d,name) == -1) return -1;

  int h = hash_function(name, d->curHashSize);
  struct UserInfo *pcNAME, *prevNAME = d->HashNAME[h];
  const char *tempID, *first_name = d->HashNAME[h]->name;
  for(pcNAME = d->HashNAME[h]; pcNAME; prevNAME = pcNAME, pcNAME = pcNAME->nextNAME){
    if(pcNAME->name && !strcmp(pcNAME->name,name)){
      tempID = pcNAME->id;
      if(!strcmp(pcNAME->name,first_name)) d->HashNAME[h] = pcNAME->nextNAME;
      else prevNAME->nextNAME = pcNAME->nextNAME;
      free(pcNAME->name);
      pcNAME = NULL;
      free(pcNAME);
      break;
    }
  }

  int i = hash_function(tempID, d->curHashSize);
  struct UserInfo *pcID, *prevID = d->HashID[i];
  const char *first_id = d->HashID[i]->id;
  for(pcID = d->HashID[i]; pcID; prevID = pcID, pcID = pcID->nextID){
    if(pcID->id && !strcmp(pcID->id,tempID)){
      if(!strcmp(pcID->id,first_id)) d->HashID[i] = pcID->nextID;
      else prevID->nextID = pcID->nextID;
      free(pcID->id);
      pcID = NULL;
      free(pcID);
      break;
    }
  }

  d->numItems--;
  return 0;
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

  int h = hash_function(id,d->curHashSize);
  struct UserInfo *t;
  for(t = d->HashID[h]; t; t=t->nextID){
    if(t->id && !strcmp(t->id,id)){
      return t->purchase;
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

  int h = hash_function(name,d->curHashSize);
  struct UserInfo *t;
  for(t = d->HashNAME[h]; t; t=t->nextNAME){
    if(t->name && !strcmp(t->name,name)){
      return t->purchase;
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
  struct UserInfo *t;
  for(int i=0; i < d->curHashSize; i++){
    for(t = d->HashID[i]; t; t = t->nextID){
      if(t->name && t->id){
        sum += fp(t->id,t->name,t->purchase);
      }
    }
  }
  return sum;
  return 0;
}