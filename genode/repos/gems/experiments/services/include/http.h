#pragma once
#include <timer_session/connection.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#include <fcntl.h>
#include <array>

namespace Services {
// A browser can open a spare TCP connection before it has a request to send.
// Keep two readers, with one JS request in flight on the Report connection.
struct Http {
    struct Handler { virtual void dispatch(char const *,std::string const &) = 0; };
    Handler &handler;
    bool const studio;
    std::string const port;
    std::string generation {"0"};
    std::string const page = read_file("/index.html");
    Timer::Connection timer;
    int listener = -1;
    static bool nonblocking(int fd) { return fcntl(fd,F_SETFL,O_NONBLOCK)>=0; }
    struct Peer {
        int fd = -1;
        unsigned long since = 0;
        std::string bytes, route, output;
        size_t sent = 0;
        bool streaming = false;
        std::string delivered;
        void stream(std::string const &generation) {
            if (!streaming) {
                streaming=true;
                output="HTTP/1.1 200 OK\r\nConnection: close\r\nCache-Control: no-store\r\n"
                       "Content-Type: text/event-stream\r\n\r\n";
            }
            if (delivered!=generation && !sent) {
                output+="data: "+generation+"\n\n";
                delivered=generation;
            }
        }
        void release() { close(fd); *this=Peer{}; }
        void respond(unsigned code,std::string const &body,bool html=false) {
            output="HTTP/1.1 "+std::to_string(code)+(code==200 ? " OK" : " Error")
                +"\r\nConnection: close\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
                 "X-Frame-Options: DENY\r\nContent-Type: "
                +(html ? "text/html" : "application/json")+"; charset=utf-8\r\nContent-Length: "
                +std::to_string(body.size())+"\r\n\r\n"+body;
        }
        enum Result { MORE, BAD, COMPLETE };
        Result parse(std::string const &port) {
            auto end=bytes.find("\r\n\r\n");
            if (end==std::string::npos) return bytes.size()>Channel::capacity ? BAD : MORE;
            auto line=bytes.find("\r\n");
            auto target=bytes.substr(0,line);
            if (!target.ends_with(" HTTP/1.1")) return BAD;
            target.resize(target.size()-9);
            bool post=target.starts_with("POST /");
            if ((!post && !target.starts_with("GET /")) ||
                target.find_first_of(" \t\r\n",post ? 5 : 4)!=std::string::npos ||
                bytes.find('\0')!=std::string::npos) return BAD;
            std::string host,origin,type;
            bool length=false;
            size_t count=0;
            while (line<end) {
                size_t next=bytes.find("\r\n",line+2);
                auto field=bytes.substr(line+2,next-line-2);
                line=next;
                auto colon=field.find(':');
                if (!colon || colon==std::string::npos) return BAD;
                auto name=field.substr(0,colon);
                for (auto &c:name) {
                    if (c>='A' && c<='Z') c+='a'-'A';
                    if (!(c>='a' && c<='z') && !(c>='0' && c<='9') && c!='-') return BAD;
                }
                auto value=field.substr(colon+1);
                value.erase(0,value.find_first_not_of(" \t"));
                value.erase(value.find_last_not_of(" \t")+1);
                if (name=="transfer-encoding" || value.empty()) return BAD;
                if (name=="content-length") {
                    if (length) return BAD;
                    length=true;
                    for (char c:value) {
                        if (c<'0' || c>'9') return BAD;
                        count=count*10+c-'0';
                        if (count>Channel::capacity) return BAD;
                    }
                }
                auto dest=name=="host" ? &host : name=="origin" ? &origin : name=="content-type" ? &type : nullptr;
                if (dest) { if (!dest->empty()) return BAD; *dest=value; }
            }
            if (host!="127.0.0.1"+port && host!="localhost"+port) return BAD;
            if (post && (!length || origin!="http://"+host || type!="application/json")) return BAD;
            if (!post && count) return BAD;
            if (end+4+count>Channel::capacity || bytes.size()>end+4+count) return BAD;
            if (bytes.size()<end+4+count) return MORE;
            route=std::move(target);
            bytes.erase(0,end+4);
            return COMPLETE;
        }
    };
    // Two browser subscribers plus the original two short-request slots.
    std::array<Peer,4> peers {};
    Peer *pending=nullptr;
    void finish(unsigned code,std::string const &body,bool html) {
        if (!pending) return;
        pending->respond(code,html ? page : body,html);
        pending=nullptr;
    }
    void poll() {
        auto now=timer.elapsed_ms();
        for (auto &p:peers) {
            if (pending==&p) continue;
            if (p.fd<0) {
                p.fd=accept(listener,nullptr,nullptr);
                if (p.fd<0) continue;
                if (!nonblocking(p.fd)) { p.release(); continue; }
                p.since=now;
            }
            // Close spare connections within one client test timeout.
            if (p.streaming) {
                char probe;
                auto n=recv(p.fd,&probe,1,0);
                if (n>=0 || (errno!=EAGAIN && errno!=EWOULDBLOCK)) { p.release(); continue; }
                if (p.output.empty()) p.stream(generation);
                if (p.output.empty()) continue;
            } else if (now-p.since>5000) { p.release(); continue; }
            if (p.output.empty() && p.route.empty()) {
                char buf[report_bytes];
                auto n=recv(p.fd,buf,sizeof(buf),0);
                if (n<0 && (errno==EAGAIN || errno==EWOULDBLOCK)) continue;
                if (n<=0) { p.release(); continue; }
                p.bytes.append(buf,n);
                switch (p.parse(port)) {
                case Peer::BAD: p.respond(400,R"({"error":"request"})"); break;
                case Peer::MORE: continue;
                case Peer::COMPLETE: break;
                }
            }
            if (studio && p.route=="GET /events" && !p.streaming) {
                unsigned streams=0;
                for (auto const &other:peers) if (other.streaming) ++streams;
                if (streams<2) p.stream(generation);
                else p.respond(503,"{}");
            }
            if (p.output.empty() && !pending) {
                pending=&p;
                handler.dispatch(p.route.c_str(),p.bytes);
            }
            while (p.sent<p.output.size()) {
                auto n=send(p.fd,p.output.data()+p.sent,p.output.size()-p.sent,0);
                if (n<0 && (errno==EAGAIN || errno==EWOULDBLOCK)) break;
                if (n<=0) { p.release(); break; }
                p.sent+=n;
                if (p.sent==p.output.size()) {
                    if (p.streaming) { p.output.clear(); p.sent=0; }
                    else p.release();
                }
            }
        }
    }
    void wake() { Libc::with_libc([&]{ poll(); }); timer.trigger_once(10000); }
    Genode::Signal_handler<Http> signal;
    Http(Libc::Env &env,Handler &h,std::string const &role)
    : handler(h),studio(role=="svc_gateway"),port(studio?":8081":role=="svc_web"?":8082":":8080"),timer(env),signal(env.ep(),*this,&Http::wake) {
        listener=socket(AF_INET,SOCK_STREAM,0);
        sockaddr_in addr {};
        addr.sin_family=AF_INET;
        addr.sin_port=htons(80);
        if (listener<0 || !nonblocking(listener) ||
            bind(listener,(sockaddr *)&addr,sizeof(addr))<0 || listen(listener,peers.size())<0) {
            Genode::error("listen failed ",errno);
            throw Failure {"HTTP socket"};
        }
        timer.sigh(signal);
        timer.trigger_once(10000); // budget 10 ms per I/O turn
        Genode::log("HTTP listening on port 80");
    }
};
}
