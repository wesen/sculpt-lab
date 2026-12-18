/* The platform calls used by the two local, text-only litehtml documents. */
#pragma once
#include <litehtml.h>
#include <litehtml/el_script.h>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>
#define STB_TRUETYPE_IMPLEMENTATION
#define STBTT_STATIC
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include <stb_truetype.h>
#pragma GCC diagnostic pop

namespace Native {
using namespace litehtml;

struct Script : el_script {
    std::string &source;
    Script(document::ptr const &doc, std::string &s) : el_script(doc), source(s) { }
    bool appendChild(element::ptr const &child) override {
        child->get_text(source);
        return true;
    }
};

struct Screen : document_container {
    int const width, height;
    uint32_t *pixels;
    std::string script;
    stbtt_fontinfo face {};
    struct Font { float scale, baseline; bool bold; };
    std::vector<position> clips;

    Screen(int w, int h, uint32_t *p) : width(w), height(h), pixels(p) { }

    element::ptr create_element(const char *tag, const string_map &,
                                const document::ptr &doc) override {
        if (!strcmp(tag, "script")) return std::make_shared<Script>(doc, script);
        return {};
    }

    uint_ptr create_font(const font_description &d, const document *, font_metrics *fm) override {
        int ascent, descent, gap, advance;
        stbtt_GetFontVMetrics(&face, &ascent, &descent, &gap);
        stbtt_GetCodepointHMetrics(&face, '0', &advance, nullptr);
        float s = stbtt_ScaleForMappingEmToPixels(&face, d.size);
        fm->font_size = d.size;
        fm->ascent = ceilf(s * ascent);
        fm->descent = ceilf(-s * descent);
        fm->height = fm->ascent + fm->descent;
        fm->ch_width = s * advance;
        int top = 0;
        stbtt_GetCodepointBox(&face, 'x', nullptr, nullptr, nullptr, &top);
        fm->x_height = s * top;
        return (uint_ptr)new Font {s, fm->ascent, d.weight >= 600};
    }
    void delete_font(uint_ptr font) override { delete (Font *)font; }

    void put(int x, int y, web_color c, int coverage = 255) {
        if (x < 0 || y < 0 || x >= width || y >= height) return;
        for (auto const &r : clips)
            if (x < r.x || x >= r.right() || y < r.y || y >= r.bottom()) return;
        auto &dst = pixels[y * width + x];
        unsigned a = c.alpha * coverage / 255;
        auto channel = [&](unsigned v, int shift) {
            return ((v*a + ((dst >> shift)&255)*(255-a)) / 255) << shift;
        };
        dst = channel(c.red,16) | channel(c.green,8) | channel(c.blue,0);
    }

    // Width and drawing traverse exactly the same glyph advances.
    float text(const char *s, Font &f, const position *at, web_color color) {
        float pen = 0;
        for (auto p = (unsigned char const *)s; *p;) {
            int cp = *p++;
            int tail = cp < 128 ? 0 : cp < 224 ? 1 : cp < 240 ? 2 : 3;
            if (tail) cp &= 0x7f >> (tail + 1);
            while (tail-- && (*p & 0xc0) == 0x80) cp = (cp<<6) | (*p++ & 63);
            int advance;
            stbtt_GetCodepointHMetrics(&face, cp, &advance, nullptr);
            if (at) {
                int w,h,dx,dy;
                auto bits = stbtt_GetCodepointBitmap(&face,f.scale,f.scale,cp,&w,&h,&dx,&dy);
                int left = lroundf(at->x + pen) + dx;
                int top = lroundf(at->y + f.baseline) + dy;
                if (bits) {
                    for (int y=0; y<h; ++y) for (int x=0; x<w; ++x) {
                        int a = bits[y*w+x];
                        put(left+x,top+y,color,a);
                        if (f.bold) put(left+x+1,top+y,color,a);
                    }
                    stbtt_FreeBitmap(bits, nullptr);
                }
            }
            pen += advance * f.scale;
        }
        return pen;
    }
    pixel_t text_width(const char *s, uint_ptr font) override {
        return text(s, *(Font *)font, nullptr, {});
    }
    void draw_text(uint_ptr, const char *s, uint_ptr font, web_color c, const position &r) override {
        text(s, *(Font *)font, &r, c);
    }
    void draw_solid_fill(uint_ptr, const background_layer &layer, const web_color &color) override {
        auto const &r = layer.clip_box;
        for (int y = std::max(0,(int)r.y); y < std::min(height,(int)r.bottom()); ++y)
            for (int x = std::max(0,(int)r.x); x < std::min(width,(int)r.right()); ++x)
                put(x,y,color);
    }
    void draw_borders(uint_ptr, const borders &b, const position &r, bool) override {
        for (int y=0; y<b.top.width; ++y)
            for (int x=0; x<r.width; ++x) put(r.x+x, r.y+y,b.top.color);
    }
    pixel_t pt_to_px(float pt) const override { return pt * 96 / 72; }
    pixel_t get_default_font_size() const override { return 16; }
    const char *get_default_font_name() const override { return "Vera"; }
    void get_viewport(position &r) const override { r = {0,0,(float)width,(float)height}; }
    void get_media_features(media_features &m) const override {
        m.type = media_type_screen;
        m.width = m.device_width = width;
        m.height = m.device_height = height;
        m.color = 8;
        m.resolution = 96;
    }
    void set_clip(const position &r, const border_radiuses &) override { clips.push_back(r); }
    void del_clip() override { clips.pop_back(); }
    void get_language(string &lang, string &culture) const override { lang="en"; culture="US"; }
    // These documents contain no links, images, gradients or external resources.
    void draw_list_marker(uint_ptr,const list_marker &) override {}
    void load_image(const char *, const char *, bool) override {}
    void get_image_size(const char *,const char *, size &s) override { s={}; }
    void draw_image(uint_ptr,const background_layer &,const string &,const string &) override {}
    void draw_linear_gradient(uint_ptr,const background_layer &,const background_layer::linear_gradient &) override {}
    void draw_radial_gradient(uint_ptr,const background_layer &,const background_layer::radial_gradient &) override {}
    void draw_conic_gradient(uint_ptr,const background_layer &,const background_layer::conic_gradient &) override {}
    void set_caption(const char *) override {}
    void set_base_url(const char *) override {}
    void link(const document::ptr &,const element::ptr &) override {}
    void on_anchor_click(const char *,const element::ptr &) override {}
    void on_mouse_event(const element::ptr &,mouse_event) override {}
    void set_cursor(const char *) override {}
    void transform_text(string &,text_transform) override {}
    void import_css(string &,const string &,string &) override {}
};
}
