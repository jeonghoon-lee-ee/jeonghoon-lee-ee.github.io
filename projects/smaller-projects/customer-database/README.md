# Customer database

Programming course, KAIST, spring 2023. Written in C.

It keeps each customer's ID, name and purchase amount in memory. You can add a customer, remove one by ID or by name, and look up a purchase amount. You can also run a function on every customer and add up the results.

I wrote it twice, behind the same set of functions:

| File | How it stores customers |
|---|---|
| [customer_manager1.c](customer_manager1.c) | In one array that doubles in size when it's full. It's simple and takes less memory, but every search starts from the top of the list |
| [customer_manager2.c](customer_manager2.c) | In two hash tables, one by ID and one by name, that point to the same records. A search goes almost straight to the customer, but the code is longer and takes more memory |

The course provided the header file, the outline of the first version and the hash function. The header and the course's test program aren't here, so this won't compile on its own.
