#include "genode_browser/toolbar.h"

#include <algorithm>

#include "base/strings/escape.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversion_utils.h"
#include "base/strings/utf_string_conversions.h"
#include "components/url_formatter/url_fixer.h"
#include "skia/ext/font_utils.h"
#include "third_party/skia/include/core/SkCanvas.h"
#include "third_party/skia/include/core/SkFont.h"
#include "third_party/skia/include/core/SkPaint.h"
#include "third_party/skia/include/core/SkTypeface.h"
#include "ui/events/event_constants.h"
#include "url/url_constants.h"

namespace genode_browser {
namespace {
constexpr int kMargin = 8;
constexpr int kButton = 40;
// One text button occupies two standard navigation button slots.
constexpr int kOfferWidth = 2 * kButton;
constexpr int kAddressLeft = kMargin + 4 * kButton;
constexpr SkColor kInk = 0xff142b39;
constexpr SkColor kMuted = 0xff536675;
constexpr SkColor kAccent = 0xff00695d;
constexpr SkColor kError = 0xffab3827;
}  // namespace

Toolbar::Toolbar(const Browser_view& view) : view_(view) {
  pixels_.allocN32Pixels(view.width, kHeight);
}

int Toolbar::AddressEnd() const {
  // Keep room for both lines of the diagnostic label at the packaged font size.
  return view_.width - 158 - (view_.offer ? kOfferWidth + kMargin : 0);
}

void Toolbar::State(const GURL& committed, bool can_back, bool can_forward,
                    double progress, const std::string& error, bool can_offer) {
  can_offer_ = can_offer;
  if (!can_offer)
    offer_status_.clear();
  can_back_ = can_back;
  can_forward_ = can_forward;
  progress_ = progress;
  error_ = error;
  // Never display URL credentials. Leave the canonical ASCII host (including
  // punycode) and scheme at the start, independent of a document's title.
  GURL::Replacements clean;
  clean.ClearUsername();
  clean.ClearPassword();
  address_ = !committed.is_valid() || committed == GURL(kStart) || committed.IsAboutBlank()
                 ? L""
                 : base::UTF8ToWide(committed.ReplaceComponents(clean).spec());
  Paint();
}

void Toolbar::OfferResult(bool sent) {
  offer_status_ = sent ? "Review in Folio" : "Link too long";
  Paint();
}

void Toolbar::SelectAddress() {
  invalid_ = false;
  editing_ = true;
  edit_ = address_;
  anchor_ = 0;
  cursor_ = edit_.size();
  Paint();
}

void Toolbar::Blur() {
  if (!editing_)
    return;
  editing_ = false;
  invalid_ = false;
  Paint();
}

Toolbar::Action Toolbar::Click(int x) {
  if (x >= kAddressLeft && x < AddressEnd()) {
    SelectAddress();
    return Action::None;
  }
  Blur();
  if (can_offer_ && x >= AddressEnd() + kMargin &&
      x < AddressEnd() + kMargin + kOfferWidth)
    return Action::Offer;
  if (x >= kMargin && x < kAddressLeft) {
    constexpr Action controls[] = {
        Action::Back, Action::Forward, Action::Reload, Action::Home};
    return controls[(x - kMargin) / kButton];
  }
  return Action::None;
}

Toolbar::Action Toolbar::Key(ui::KeyboardCode key, uint32_t character, int flags) {
  const bool ctrl = flags & ui::EF_CONTROL_DOWN;
  const bool shift = flags & ui::EF_SHIFT_DOWN;
  if (ctrl && key == ui::VKEY_Q)
    return Action::Quit;
  if (ctrl && key == ui::VKEY_D && view_.offer)
    return Action::Offer;
  if (ctrl && key == ui::VKEY_L) {
    SelectAddress();
    return Action::None;
  }
  if ((ctrl && key == ui::VKEY_R) || key == ui::VKEY_F5)
    return Action::Reload;
  if (flags & ui::EF_ALT_DOWN) {
    if (key == ui::VKEY_LEFT)
      return Action::Back;
    if (key == ui::VKEY_RIGHT)
      return Action::Forward;
    if (key == ui::VKEY_HOME)
      return Action::Home;
  }
  if (!editing_)
    return Action::None;
  if (key == ui::VKEY_RETURN)
    return Action::Navigate;
  if (key == ui::VKEY_ESCAPE || key == ui::VKEY_TAB) {
    Blur();
    return Action::None;
  }

  const size_t start = std::min(cursor_, anchor_);
  const size_t end = std::max(cursor_, anchor_);
  if (ctrl && key == ui::VKEY_A) {
    anchor_ = 0;
    cursor_ = edit_.size();
  } else if (key == ui::VKEY_HOME || key == ui::VKEY_END ||
             key == ui::VKEY_LEFT || key == ui::VKEY_RIGHT) {
    if (key == ui::VKEY_HOME)
      cursor_ = 0;
    if (key == ui::VKEY_END)
      cursor_ = edit_.size();
    if (key == ui::VKEY_LEFT)
      cursor_ = !shift && start != end ? start : cursor_ - (cursor_ > 0);
    if (key == ui::VKEY_RIGHT)
      cursor_ = !shift && start != end ? end : std::min(cursor_ + 1, edit_.size());
    if (!shift)
      anchor_ = cursor_;
  } else {
    const bool backspace = key == ui::VKEY_BACK;
    const bool del = key == ui::VKEY_DELETE;
    const bool insert = !ctrl && character >= 0x20 && character != 0x7f &&
                        base::IsValidCodepoint(character);
    if (!insert && !backspace && !del)
      return Action::None;
    invalid_ = false;
    if (start != end)
      edit_.erase(start, end - start);
    cursor_ = start;
    if (insert && edit_.size() < url::kMaxURLChars)
      edit_.insert(cursor_++, 1, static_cast<wchar_t>(character));
    if (start == end && backspace && cursor_)
      edit_.erase(--cursor_, 1);
    if (start == end && del && cursor_ < edit_.size())
      edit_.erase(cursor_, 1);
    anchor_ = cursor_;
  }
  Paint();
  return Action::None;
}

GURL Toolbar::Destination() {
  std::string text;
  base::TrimWhitespaceASCII(base::WideToUTF8(edit_), base::TRIM_ALL, &text);
  if (text.empty())
    return GURL(kStart);
  // Chromium distinguishes bare host:port input from an explicit scheme.
  // Only run this fixup on user-typed text, never on a page-provided URL.
  url::Parsed parts;
  url_formatter::SegmentURL(text, &parts);
  GURL url;
  if (parts.scheme.is_valid() || text.find("://") != std::string::npos) {
    url = GURL(text);
  } else {
    const bool search = text.find_first_of(" \t") != std::string::npos ||
                        (text.find('.') == std::string::npos && !parts.port.is_valid());
    url = GURL(search ? "https://en.wikipedia.org/w/index.php?search=" +
                            base::EscapeQueryParamValue(text, true)
                      : "https://" + text);
  }
  if (url.is_valid() && url.SchemeIsHTTPOrHTTPS() &&
      !url.has_username() && !url.has_password()) {
    return url;
  }
  invalid_ = true;
  Paint();
  return GURL();
}

void Toolbar::Paint() {
  SkCanvas c(pixels_);
  c.clear(0xffedf2f3);
  SkPaint p;
  p.setAntiAlias(true);
  p.setStrokeWidth(2);
  p.setStrokeCap(SkPaint::kRound_Cap);
  auto line = [&](float x, float y, float x2, float y2) {
    c.drawLine(x, y, x2, y2, p);
  };
  auto center = [](int i) { return kMargin + kButton * i + kButton / 2; };
  auto arrow = [&](int x, int sign, bool enabled) {
    p.setColor(enabled ? kInk : 0xffa9b7c0);
    line(x - 8, 30, x + 8, 30);
    line(x, 22, x + sign * 8, 30);
    line(x, 38, x + sign * 8, 30);
  };
  arrow(center(0), -1, can_back_);
  arrow(center(1), 1, can_forward_);
  const int reload = center(2), home = center(3);
  p.setColor(kInk);
  p.setStyle(SkPaint::kStroke_Style);
  c.drawArc(SkRect::MakeXYWH(reload - 8, 22, 16, 16), 5, 310, false, p);
  line(reload + 7, 18, reload + 7, 25);
  line(reload, 25, reload + 7, 25);
  line(home - 10, 30, home, 21);
  line(home, 21, home + 10, 30);
  line(home - 7, 28, home - 7, 38);
  line(home + 7, 28, home + 7, 38);
  line(home - 7, 38, home + 7, 38);

  const int right = AddressEnd();
  const SkRect field = SkRect::MakeLTRB(kAddressLeft, 11, right, 49);
  p.setStyle(SkPaint::kFill_Style);
  p.setColor(SK_ColorWHITE);
  c.drawRoundRect(field, 11, 11, p);
  p.setStyle(SkPaint::kStroke_Style);
  p.setColor(editing_ ? kAccent : 0xffd4dfe3);
  p.setStrokeWidth(editing_ ? 2 : 1);
  c.drawRoundRect(field, 11, 11, p);
  p.setStyle(SkPaint::kFill_Style);

  const auto face = skia::DefaultTypeface();
  SkFont font(face, 14);
  auto measure = [&](const std::string& s) {
    return font.measureText(s.data(), s.size(), SkTextEncoding::kUTF8);
  };
  c.save();
  const float left = kAddressLeft + 13;
  const float limit = right - 13;
  c.clipRect(SkRect::MakeLTRB(left - 1, 12, limit + 1, 48));
  const auto& value = editing_ ? edit_ : address_;
  const std::string label = base::WideToUTF8(value);
  float offset = left;
  if (editing_) {
    float caret = measure(base::WideToUTF8(edit_.substr(0, cursor_)));
    float anchor = measure(base::WideToUTF8(edit_.substr(0, anchor_)));
    if (cursor_ == anchor_)
      offset -= std::max(0.0f, caret - (limit - left));
    if (cursor_ != anchor_) {
      p.setColor(0xffb6e6d9);
      c.drawRect(SkRect::MakeLTRB(offset + std::min(caret, anchor), 18,
                                offset + std::max(caret, anchor), 42), p);
    } else {
      p.setColor(kAccent);
      line(offset + caret, 21, offset + caret, 39);
    }
  }
  p.setColor(label.empty() ? kMuted : kInk);
  if (!editing_ && label.empty())
    c.drawString("Enter a URL or search Wikipedia", left, 35, font, p);
  else
    c.drawString(label.c_str(), offset, 35, font, p);
  c.restore();

  int status_left = right + 16;
  if (view_.offer) {
    const int x = right + kMargin;
    p.setColor(can_offer_ ? kAccent : 0xffd4dfe3);
    c.drawRoundRect(SkRect::MakeXYWH(x, 11, kOfferWidth, 38), 9, 9, p);
    p.setColor(can_offer_ ? SK_ColorWHITE : kMuted);
    c.drawString("Save", x + (kOfferWidth - measure("Save")) / 2, 35, font, p);
    status_left += kOfferWidth + kMargin;
  }
  font.setSize(12);
  p.setColor(kInk);
  c.drawString("Single process", status_left, 26, font, p);
  p.setColor(!invalid_ && error_.empty() ? kMuted : kError);
  const char* status = offer_status_.empty() ? "Temporary profile" : offer_status_.c_str();
  c.drawString(invalid_ ? "Check address" : error_.empty() ? status : error_.c_str(),
               status_left, 42, font, p);
  p.setColor(0xffc3d1d7);
  c.drawRect(SkRect::MakeXYWH(0, kHeight - 1, view_.width, 1), p);
  if (progress_ < 1.0) {
    p.setColor(kAccent);
    c.drawRect(SkRect::MakeXYWH(0, kHeight - 3, progress_ * view_.width, 3), p);
  }
  view_.present(view_.context, pixels_.getPixels(), pixels_.width(),
                pixels_.height(), pixels_.rowBytes(), 0);
}

}  // namespace genode_browser
