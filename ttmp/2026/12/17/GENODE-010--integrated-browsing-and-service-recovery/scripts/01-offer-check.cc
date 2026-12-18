#include "base/json/json_writer.h"
#include "base/strings/utf_string_conversions.h"
#include "base/values.h"
#include "content/public/browser/web_contents.h"
#include "url/gurl.h"
bool Offer(content::WebContents& page) {
  auto& address = page.GetLastCommittedURL();
  if (!address.is_valid() || !address.SchemeIsHTTPOrHTTPS() ||
      address.has_username() || address.has_password()) return false;
  GURL::Replacements clear;
  clear.ClearQuery();
  clear.ClearRef();
  base::Value::Dict record;
  record.Set("url", address.ReplaceComponents(clear).spec());
  record.Set("title", base::UTF16ToUTF8(page.GetTitle()));
  return base::WriteJson(record).has_value();
}
