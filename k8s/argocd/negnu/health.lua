-- Display the last observation. Offline consumers verify the signed bytes.
local s = obj.status
local waiting = {status = "Progressing", message = "Waiting for NeGNU SHUE"}
if not s or not obj.spec or not obj.metadata or obj.metadata.deletionTimestamp
   or not obj.metadata.uid or not obj.metadata.generation
   or s.observedGeneration ~= obj.metadata.generation or s.requestUID ~= obj.metadata.uid then
  return waiting
end
if s.phase == "Degraded" then
  return {status = "Degraded", message = "NeGNU SHUE rejected the release or runtime state"}
end
if s.phase ~= "Verified" or not s.release or s.release ~= obj.spec.release
   or type(s.envelope) ~= "string" or s.envelope == "" or type(s.validUntil) ~= "number" then
  return waiting
end
if not os or not os.time or os.time() >= s.validUntil then return waiting end
return {status = "Healthy", message = "NeGNU SHUE verified release " .. s.release .. " (valid until Unix " .. s.validUntil .. ")"}
