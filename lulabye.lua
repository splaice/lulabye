-- Loaded from the user's bindings.lua. Create the hold marker synchronously
-- so a quick tap released before the worker starts cannot leave it recording.
local marker = os.getenv("XDG_RUNTIME_DIR") .. "/lulabye.held"
local binary = os.getenv("HOME") .. "/Projects/lulabye/lulabye"
if os.getenv("LULABYE_NATIVE") == "1" then binary = binary .. "-native" end
o.bind_hold("SUPER + CTRL + M", "LulaBye dictation", function()
  local file = assert(io.open(marker, "w"))
  file:close()
  hl.exec_cmd(string.format("%q hold --type", binary))
end, "Finish LulaBye dictation", function()
  os.remove(marker)
end)
