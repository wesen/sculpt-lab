#pragma once
#include <sqlite3.h>
#include <memory>
#include <dirent.h>
// Genode libc sys/time.h includes narrowing inline helpers.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wconversion"
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <cstdio>
#pragma GCC diagnostic pop
#include <cerrno>
#include <string>
#include <string_view>

class Database {
    sqlite3 *db = nullptr;
    using Text = std::string;
    Text directory {};
    using Statement = std::unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)>;
    void check(int rc) const { if (rc!=SQLITE_OK) throw rc; }
    void exec(char const *sql) { check(sqlite3_exec(db,sql,nullptr,nullptr,nullptr)); }
    Text scalar(char const *sql, Text const &request={}) {
        sqlite3_stmt *raw=nullptr;
        check(sqlite3_prepare_v2(db,sql,-1,&raw,nullptr));
        Statement stmt(raw,sqlite3_finalize);
        if (sqlite3_bind_parameter_count(raw))
            check(sqlite3_bind_text(raw,1,request.data(),int(request.size()),SQLITE_TRANSIENT));
        int rc=sqlite3_step(raw);
        if (rc==SQLITE_DONE) return {};
        if (rc!=SQLITE_ROW) throw rc;
        auto p=sqlite3_column_text(raw,0);
        if (!p) throw SQLITE_MISMATCH;
        Text value(reinterpret_cast<char const *>(p),sqlite3_column_bytes(raw,0));
        rc=sqlite3_step(raw);
        if (rc!=SQLITE_DONE) throw rc;
        return value;
    }
    Text sdk(Text const &r, Text const &owner) {
        // Only the original Studio supervisor selects a database in JSON.
        auto name=owner.empty()?scalar("SELECT json_extract(?1,'$.name')",r):owner;
        if (name.empty() || name.size()>32 ||
            name.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_")!=Text::npos)
            return R"({"error":"database name"})";
        auto sql=scalar("SELECT json_extract(?1,'$.sql')",r);
        auto args=scalar("SELECT json_extract(?1,'$.args')",r);
        Database file;
        check(sqlite3_open((directory+"app-"+name+".db").c_str(),&file.db));
        sqlite3_limit(file.db,SQLITE_LIMIT_ATTACHED,0);
        file.exec("PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL;");
        if (scalar("SELECT json_extract(?1,'$.init')",r)=="1") {
            file.exec(sql.c_str());
            return R"({"value":null})";
        }
        auto value=file.scalar(sql.c_str(),args);
        if (value.empty()) value="null";
        if (scalar("SELECT json_valid(?1)",value)!="1") return R"({"error":"expected JSON"})";
        return "{\"value\":"+value+"}";
    }
    bool ensure_documents() const {
        auto path=directory+"Documents";
        struct stat info {};
        if (!lstat(path.c_str(),&info)) return S_ISDIR(info.st_mode);
        return errno==ENOENT && !mkdir(path.c_str(),0700);
    }

    // SQLite's JSON reader accepts lone surrogate escapes. Check the decoded
    // bytes on both read and write, including files added outside this service.
    static bool document_text(std::string_view s) {
        if (s.size()>2048) return false;
        while (!s.empty()) {
            unsigned char lead=s.front();
            s.remove_prefix(1);
            if (!lead) return false;
            if (lead<0x80) continue;
            if (lead<0xc2 || lead>0xf4) return false;
            unsigned n=lead<0xe0?1:lead<0xf0?2:3;
            if (s.size()<n) return false;
            unsigned char next=s.front();
            // Exclude overlong encodings, surrogate code points and values above U+10FFFF.
            if ((lead==0xe0 && next<0xa0) || (lead==0xed && next>=0xa0) ||
                (lead==0xf0 && next<0x90) || (lead==0xf4 && next>=0x90)) return false;
            while (n--) {
                if ((s.front()&0xc0)!=0x80) return false;
                s.remove_prefix(1);
            }
        }
        return true;
    }

    // A single Records entrypoint serializes comparison and replacement.
    Text document(Text const &r,bool update) {
        // SQLite 3.44 truncates strings at escaped NUL. Skip escaped backslashes.
        for (auto i=r.find('\\');i!=Text::npos;i=r.find('\\',i+2))
            if (r.compare(i,6,"\\u0000")==0) return R"({"error":"NUL in text"})";
        auto name=scalar("SELECT json_extract(?1,'$.name')",r);
        if (name.empty() || name.size()>128 || Text(" ._-").find(name.front())!=Text::npos ||
            name.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ._-")!=Text::npos ||
            !(name.ends_with(".md") || name.ends_with(".txt")))
            return R"({"error":"document name"})";
        if (!ensure_documents()) return R"({"error":"Documents unavailable"})";
        Text root=directory+"Documents/", path=root+name, old;
        struct stat info {};
        bool exists=lstat(path.c_str(),&info)==0;
        if (exists) {
            if (!S_ISREG(info.st_mode) || info.st_size<0 || info.st_size>2048)
                return R"({"error":"unsupported document"})";
            int fd=::open(path.c_str(),O_RDONLY|O_NOFOLLOW);
            if (fd<0) return R"({"error":"open failed"})";
            old.resize(size_t(info.st_size));
            auto n=old.empty()?0 : ::read(fd,old.data(),old.size());
            if (::close(fd) || n<0 || size_t(n)!=old.size() || !document_text(old))
                return R"({"error":"read failed"})";
        } else if (errno!=ENOENT) return R"({"error":"document lookup"})";
        if (!update) return exists ? "{\"value\":"+scalar("SELECT json_quote(?1)",old)+"}"
                                   : R"({"error":"missing document"})";

        auto expected=scalar("SELECT coalesce(json_type(?1,'$.expected'),'')",r);
        if (exists ? expected!="text" || old!=scalar("SELECT json_extract(?1,'$.expected')",r)
                   : expected!="null")
            return R"({"error":"document changed"})";
        if (scalar("SELECT coalesce(json_type(?1,'$.body'),'')",r)!="text")
            return R"({"error":"document body"})";
        auto body=scalar("SELECT json_extract(?1,'$.body')",r);
        if (!document_text(body)) return R"({"error":"expected UTF-8 up to 2048 bytes"})";

        // Reclaim an unfinished replacement after a restart. Application
        // names cannot refer to the staging file.
        Text temp=root+".pending";
        if (::unlink(temp.c_str()) && errno!=ENOENT) return R"({"error":"staging file"})";
        int fd=::open(temp.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
        if (fd<0) return R"({"error":"create failed"})";
        auto n=body.empty()?0 : ::write(fd,body.data(),body.size());
        bool complete=n>=0 && size_t(n)==body.size() && !::fsync(fd);
        if (::close(fd) || !complete || ::rename(temp.c_str(),path.c_str())) {
            ::unlink(temp.c_str());
            return R"({"error":"write failed"})";
        }
        return "{\"value\":"+std::to_string(n)+"}";
    }

    Text listing(Text path) {
        if (path=="/data/Documents") {
            if (!ensure_documents()) return R"({"error":"Documents unavailable"})";
            path=directory+"Documents";
        } else if (path!="/" && path!="/data" && path!="/tmp" && path!="/dev")
            return R"({"error":"directory"})";
        std::unique_ptr<DIR,int(*)(DIR*)> dir(opendir(path.c_str()),closedir);
        if (!dir) return R"({"error":"directory unavailable"})";
        Text rows;
        for (;;) {
            errno=0;
            auto entry=readdir(dir.get());
            if (!entry) {
                if (errno) return R"({"error":"directory read"})";
                break;
            }
            Text name(entry->d_name);
            if (name=="." || name=="..") continue;
            auto file=(path=="/" ? Text() : path)+"/"+name;
            struct stat info {};
            if (lstat(file.c_str(),&info)) continue; // transient journal
            if (!rows.empty()) rows+=",";
            rows+="{\"name\":"+scalar("SELECT json_quote(?1)",name)
                +",\"directory\":"+(S_ISDIR(info.st_mode)?"true":"false")
                +",\"size\":"+std::to_string(info.st_size)+"}";
            // Leave space for the response envelope and the caller's serialization.
            if (rows.size()>32768) return R"({"error":"directory too large"})";
        }
        return "{\"value\":["+rows+"]}";
    }
    Text read(Text const &r) {
        auto value=scalar(R"SQL(
            SELECT json_object('id',id,'title',title,'folder',folder,'body',body,'revision',revision)
            FROM docs WHERE id=json_extract(?1,'$.id') AND json_type(?1,'$.id')='integer'
        )SQL",r);
        return value.empty()?R"({"error":"missing"})":value;
    }
public:
    Database() = default;
    Database(Database const &)=delete;
    Database &operator=(Database const &)=delete;
    ~Database() { if(db) sqlite3_close(db); }
    void open(char const *path) {
        directory=path;
        directory.resize(directory.find_last_of('/')+1);
        check(sqlite3_open(path,&db));
        exec("PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; PRAGMA temp_store=MEMORY;");
        exec(R"SQL(
          CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 1,
            folder TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
            CHECK(length(CAST(json_quote(folder) AS BLOB)) BETWEEN 3 AND 66),
            CHECK(length(CAST(json_quote(title) AS BLOB)) BETWEEN 3 AND 130),
            CHECK(length(CAST(json_quote(body) AS BLOB))<=2050));
          CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(folder,title,body);
          CREATE TRIGGER IF NOT EXISTS docs_insert AFTER INSERT ON docs BEGIN
            INSERT INTO terms(rowid,folder,title,body) VALUES(new.id,new.folder,new.title,new.body);
          END;
          CREATE TRIGGER IF NOT EXISTS docs_update AFTER UPDATE ON docs BEGIN
            UPDATE terms SET folder=new.folder,title=new.title,body=new.body WHERE rowid=new.id;
          END;
        )SQL");
    }
    char const *error() const { return sqlite3_errmsg(db); }
    // A null label is reserved for the in-process startup check and host model.
    Text run(Text const &r, char const *caller=nullptr) {
        Text owner;
        std::string_view label=caller ? caller : "";
        if (caller) {
            constexpr std::string_view prefix="fleet -> ", suffix=" -> call";
            if (label=="manager -> call") owner="_studio";
            else if (label.starts_with(prefix)) {
                label.remove_prefix(prefix.size());
                if (label.ends_with(suffix)) label.remove_suffix(suffix.size());
                // App identifiers begin with a letter. The catalog starts with '_'.
                if (label.empty() || label.front()<'a' || label.front()>'z')
                    return R"({"error":"database route"})";
                owner=label;
            } else if (label!="application -> call" && label!="alpha -> call" && label!="beta -> call")
                return R"({"error":"database route"})";
        }
        if (scalar("SELECT json_valid(?1)",r)!="1") return R"({"error":"invalid"})";
        auto op=scalar("SELECT coalesce(json_extract(?1,'$.op'),'')",r);
        if ((owner=="files" || owner=="notebook") && (op=="readfile" || op=="writefile"))
            return document(r,op=="writefile");
        if (owner=="files") {
            if (op!="listdir") return R"({"error":"directory operation"})";
            return listing(scalar("SELECT json_extract(?1,'$.path')",r));
        }
        if (op=="sdk" && (!owner.empty() || label=="application -> call")) return sdk(r,owner);
        if (!owner.empty()) return R"({"error":"database operation"})";
        if (op=="get") return read(r);
        if (op=="check") {
            return scalar(R"SQL(SELECT json_object('integrity',(SELECT integrity_check FROM pragma_integrity_check LIMIT 1),
              'version',sqlite_version(),'journal',(SELECT journal_mode FROM pragma_journal_mode),
              'count',(SELECT count(*) FROM docs)))SQL");
        }
        if (op=="list" || op=="search") {
            // Eight summaries fit the local channel even at maximum escaped label sizes.
            return scalar(R"SQL(
             WITH input AS (
                SELECT coalesce(json_extract(?1,'$.q'),'') AS q,
                       max(0,cast(coalesce(json_extract(?1,'$.offset'),0) AS INTEGER)) AS skip
             ), matched AS (
                SELECT id,title,folder,revision FROM docs,input
                 WHERE q='' OR id IN (SELECT rowid FROM terms
                    WHERE terms MATCH ('"' || replace((SELECT q FROM input),'"','""') || '"'))
             )
             SELECT json_object('total',(SELECT count(*) FROM matched),'items',
                  json_group_array(json_object('id',id,'title',title,'folder',folder,'revision',revision)))
             FROM (SELECT * FROM matched ORDER BY id DESC LIMIT 8 OFFSET (SELECT skip FROM input))
            )SQL",r);
        }
        if (op!="create" && op!="save") return R"({"error":"unknown operation"})";
        if (scalar(R"SQL(SELECT coalesce(json_type(?1,'$.title')='text' AND json_type(?1,'$.folder')='text'
                              AND json_type(?1,'$.body')='text',0))SQL",r)!="1")
            return R"({"error":"invalid fields"})";
        exec("BEGIN IMMEDIATE");
        try {
            auto id=op=="create" ? scalar(R"SQL(
               INSERT INTO docs(title,folder,body)
               VALUES(json_extract(?1,'$.title'),json_extract(?1,'$.folder'),json_extract(?1,'$.body'))
               RETURNING id)SQL",r) : scalar(R"SQL(
               UPDATE docs SET title=json_extract(?1,'$.title'),folder=json_extract(?1,'$.folder'),
                               body=json_extract(?1,'$.body'),revision=revision+1
                WHERE id=json_extract(?1,'$.id') AND revision=json_extract(?1,'$.revision')
                  AND json_type(?1,'$.id')='integer' AND json_type(?1,'$.revision')='integer'
               RETURNING id)SQL",r);
            if (id.empty()) {
                exec("ROLLBACK");
                return R"({"error":"conflict","current":)"+read(r)+"}";
            }
            auto result=read("{\"id\":"+id+"}");
            exec("COMMIT");
            return result;
        } catch (int rc) {
            if (!sqlite3_get_autocommit(db)) exec("ROLLBACK");
            if (rc==SQLITE_CONSTRAINT) return R"({"error":"field size"})";
            throw;
        }
    }
};
