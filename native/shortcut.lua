-- Run the real binding with mocked compositor calls and a private marker.
local marker = os.getenv("XDG_RUNTIME_DIR") .. "/lulabye.held"
local function held()
  local f = io.open(marker, "r")
  if f then f:close() end
  return f ~= nil
end
local press, release, launched
o = { bind_hold = function(key, _, down, _, up)
  assert(key == "SUPER + CTRL + M")
  press, release = down, up
end }
hl = { exec_cmd = function(cmd)
  assert(held())
  assert(cmd:match("lulabye%-native\" hold %-%-type$"))
  launched = true
end }
dofile(arg[1])
assert(not held())
press()
assert(launched)
release()
assert(not held())
