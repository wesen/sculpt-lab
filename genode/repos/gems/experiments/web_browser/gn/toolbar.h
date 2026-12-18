// Browser controls are drawn in the browser process, outside the page viewport.
#ifndef GENODE_BROWSER_TOOLBAR_H_
#define GENODE_BROWSER_TOOLBAR_H_

#include <string>

#include "genode_browser/browser_api.h"
#include "third_party/skia/include/core/SkBitmap.h"
#include "ui/events/keycodes/keyboard_codes.h"
#include "url/gurl.h"

namespace genode_browser {

inline constexpr char kStart[] = "file:///assets/start.html";

class Toolbar {
 public:
  enum class Action { None, Back, Forward, Reload, Home, Navigate, Offer, Quit };
  // The 40-pixel pointer targets have 10 pixels of vertical margin.
  static constexpr int kHeight = 60;

  explicit Toolbar(const Browser_view& view);
  void State(const GURL& committed, bool can_back, bool can_forward,
             double progress, const std::string& error, bool can_offer);
  void OfferResult(bool sent);
  bool editing() const { return editing_; }
  void Blur();
  Action Click(int x);
  Action Key(ui::KeyboardCode key, uint32_t character, int flags);
  GURL Destination();

 private:
  void Paint();
  void SelectAddress();
  int AddressEnd() const;
  const Browser_view& view_;
  SkBitmap pixels_;
  std::wstring address_, edit_;
  std::string error_, offer_status_;
  bool can_offer_ = false;
  size_t cursor_ = 0, anchor_ = 0;
  bool editing_ = false, invalid_ = false, can_back_ = false, can_forward_ = false;
  double progress_ = 1.0;
};

}  // namespace genode_browser
#endif
