#pragma once
#include <algorithm>
#include <cctype>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <toml++/toml.hpp>
#include <vector>

namespace cleanup {
using namespace std;

inline string lower(string s) {
  for (char &c : s)
    c = tolower(static_cast<unsigned char>(c));
  return s;
}
inline bool word(char c) {
  return isalnum(static_cast<unsigned char>(c)) || c == '_' ||
         static_cast<unsigned char>(c) >= 128;
}
inline filesystem::path config(const filesystem::path &root) {
  if (auto path = getenv("LULABYE_CONFIG"))
    return path;
  filesystem::path base;
  if (auto path = getenv("XDG_CONFIG_HOME"); path && *path)
    base = path;
  else if (auto home = getenv("HOME"))
    base = filesystem::path(home) / ".config";
  auto file = base / "lulabye/vocabulary.toml";
  return !base.empty() && filesystem::exists(file) ? file
                                                   : root / "vocabulary.toml";
}

struct Settings {
  bool cap, punct;
  vector<pair<string, string>> rules;
};

inline Settings load(const filesystem::path &path) {
  auto doc = toml::parse_file(path.string());
  bool cap = doc["capitalize"].value_or(true),
       punct = doc["punctuate"].value_or(true);
  vector<pair<string, string>> rules;
  if (auto table = doc["replacements"].as_table())
    for (auto &[key, val] : *table) {
      auto replacement = val.value<string>();
      if (key.str().empty() || !replacement || replacement->empty() ||
          replacement->find_first_of("\r\n\t") != string::npos)
        throw runtime_error(
            "Expected non-empty single-line vocabulary entries");
      rules.emplace_back(string(key.str()), *replacement);
    }
  if (punct)
    rules.insert(rules.end(), {{"question mark", "?"},
                               {"exclamation mark", "!"},
                               {"exclamation point", "!"},
                               {"full stop", "."},
                               {"comma", ","}});
  return {cap, punct, std::move(rules)};
}

inline string format(const string &text, const filesystem::path &path) {
  auto [cap, punct, rules] = load(path);
  for (auto &rule : rules)
    rule.first = lower(std::move(rule.first));
  stable_sort(rules.begin(), rules.end(),
              [](auto &a, auto &b) { return a.first.size() > b.first.size(); });
  string out, source = lower(text);
  bool start = true, question = false;
  size_t sentence = 0;
  for (size_t i = 0; i < text.size();) {
    if (isspace(static_cast<unsigned char>(text[i]))) {
      i++;
      continue;
    }
    size_t end = i + 1;
    if (word(text[i]))
      while (end < text.size() && word(text[end]))
        end++;
    string token = text.substr(i, end - i);
    bool replaced = false;
    for (auto &[from, to] : rules) {
      size_t after = i + from.size();
      if (source.compare(i, from.size(), from) == 0 &&
          (after == text.size() || !word(text[after]))) {
        token = to;
        end = after;
        replaced = true;
        break;
      }
    }
    bool mark = token.size() == 1 &&
                string_view(".,?!:;").find(token[0]) != string_view::npos;
    if (!out.empty() && !mark &&
        isspace(static_cast<unsigned char>(text[i - 1])))
      out += ' ';
    if (word(token.front())) {
      auto first = lower(token);
      if (start)
        sentence = out.size();
      // A short greeting can precede a direct question. Avoid treating
      // embedded questions ("tell me how ...") as direct questions.
      bool greeting = false;
      if (punct && !start && out.size() - sentence <= 24) {
        auto prefix = lower(out.substr(sentence));
        auto last = prefix.find_last_not_of(" ,");
        if (last != string::npos)
          prefix.resize(last + 1);
        greeting = prefix == "hey" || prefix == "hi" || prefix == "hello" ||
                   prefix == "dude" || prefix == "you dude" ||
                   prefix == "yo dude" || prefix == "hey dude";
      }
      if (start || greeting) {
        static const vector<string> questions = {
            "who", "what",  "where", "when",   "why",  "how", "which",
            "can", "could", "would", "should", "will", "is",  "are",
            "was", "were",  "do",    "does",   "did",  "has", "have"};
        question =
            find(questions.begin(), questions.end(), first) != questions.end();
        if (greeting && question && out.ends_with(' ') && !out.ends_with(", "))
          out.insert(out.size() - 1, ",");
      }
      if (cap && !replaced && (start || first == "i"))
        token[0] = toupper(static_cast<unsigned char>(token[0]));
      start = false;
    }
    out += token;
    if (token == "?" || token == "!" ||
        (token == "." && (end == text.size() || text[end] == ' ')))
      start = true;
    i = end;
  }
  if (punct && !out.empty() && word(out.back()))
    out += question ? '?' : '.';
  return out;
}
} // namespace cleanup
