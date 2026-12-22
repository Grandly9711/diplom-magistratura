-- Argo CD evaluates a single SecureWorkload. The status writer publishes the
-- outcome for a generation; consumers verify the signed attestation separately.
local waiting = {status = "Progressing", message = "Waiting for the current generation"}
local meta, status = obj.metadata, obj.status
if type(meta) ~= "table" or type(status) ~= "table" then return waiting end
local gen = meta.generation
-- The Lua runtime represents Kubernetes integers as doubles.
if type(gen) ~= "number" or gen < 1 or gen >= 9007199254740992 or gen % 1 ~= 0
    or status.observedGeneration ~= gen or type(status.conditions) ~= "table" then
    return waiting
end

local verified, verifiedCount, progressing = false, 0, false
local message = "Verified outcome recorded for this generation"
for _, condition in ipairs(status.conditions) do
    if type(condition) ~= "table" then return waiting end
    if condition.observedGeneration == gen then
        local kind, value = condition.type, condition.status
        if value == "True" and (kind == "Rejected" or kind == "AttentionRequired") then
            return {status = "Degraded", message = kind}
        end
        if kind == "Verified" then
            verifiedCount = verifiedCount + 1
            verified = value == "True"
            if condition.reason == "OutcomeVerifiedAsOf" and type(condition.message) == "string" and condition.message ~= "" then
                message = condition.message
            end
        elseif kind == "Progressing" and value == "True" then
            progressing = true
        end
    end
end

if meta.deletionTimestamp ~= nil or progressing or verifiedCount ~= 1 or not verified then return waiting end
local attestation = status.attestation
-- The health contract requires a published digest. The consumer checks the
-- digest of the actual envelope and its signature using enrolled public roots.
if type(attestation) ~= "table" or type(attestation.digest) ~= "string" or attestation.digest == "" then
    return {status = "Progressing", message = "Waiting for the attestation digest"}
end
return {status = "Healthy", message = message}
