#include <sqlite3.h>
#include <stdio.h>
static int row(void *unused,int n,char **values,char **names) {
    for (int i=0;i<n;i++) printf("%s=%s\n",names[i],values[i]); return 0;
}
int main(void) {
    sqlite3 *db;
    if (sqlite3_open(":memory:",&db)) return 1;
    int result=sqlite3_exec(db, "CREATE VIRTUAL TABLE docs USING fts5(body);"
       "INSERT INTO docs VALUES('a document') RETURNING rowid;"
       "SELECT sqlite_version() AS version,json_object('matches',count(*)) AS fts FROM docs WHERE docs MATCH 'document';",
       row,0,0);
    if(result) fprintf(stderr,"%s\n",sqlite3_errmsg(db));
    sqlite3_close(db); return result;
}
