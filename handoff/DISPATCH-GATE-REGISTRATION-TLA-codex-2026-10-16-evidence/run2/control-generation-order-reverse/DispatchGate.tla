--------------------------- MODULE DispatchGate ---------------------------
EXTENDS Naturals, FiniteSets, TLC

\* Bounded abstraction of the gate_ports.go contract, not a runtime adapter.
\* Every store action is atomic: parent/child locking, authentication, complete
\* immutable history and authoritative reads are assumptions of this model.
\* Attempts name distinct physical requests with pre-existing Guard/reservation.
\* There is no same-Effect retry, Operation FSM, proof verifier or route resolver.
CONSTANTS Clusters, Attempts, ClusterOf, MaxClaimEpoch, MaxChanges,
          MaxTrustEpoch, ContinuityKnown, MaxRosterVersion, MaxClusterGeneration

ASSUME /\ Clusters # {} /\ Attempts # {}
       /\ ClusterOf \in [Attempts -> Clusters]
       /\ MaxClaimEpoch >= 1 /\ MaxChanges >= 0 /\ MaxTrustEpoch >= 1
       /\ MaxRosterVersion >= 1 /\ MaxClusterGeneration >= 1
       /\ ContinuityKnown \in BOOLEAN

VARIABLES gate, command, marker, worker
vars == <<gate, command, marker, worker>>
SingleCluster == [a \in Attempts |-> CHOOSE c \in Clusters : TRUE]
SelfCluster == [a \in Attempts |-> a]

Stages == {"Open", "Closed", "Quiescing", "Draining", "Drained", "Changing", "Suspended"}
UseStates == {"Missing", "Unused", "UseAuthorized", "Refused"}
ClosedStages == Stages \ {"Open"}
AbortStages == {"Quiescing", "Draining", "Drained"}
NoBasis == [purpose |-> "None", version |-> 0, epoch |-> 0,
            ledger |-> 0, trust |-> 0, change |-> 0, barrier |-> 0,
            roster |-> 0, incarnation |-> 0]
NoMarker == [state |-> "Missing", number |-> 0, version |-> 0, epoch |-> 0,
             claim |-> 0, grants |-> 0, sends |-> 0, complete |-> FALSE,
             hold |-> FALSE, commitStage |-> "None", useStage |-> "None",
             commitVersion |-> 0, commitEpoch |-> 0, commitClaim |-> 0,
             commitLive |-> FALSE, useClaim |-> 0, useLive |-> FALSE,
             useVersion |-> 0, useEpoch |-> 0, sendStage |-> "None",
             claimAtSend |-> 0, roster |-> 0, incarnation |-> 0,
             commitRoster |-> 0, commitIncarnation |-> 0,
             useRoster |-> 0, useIncarnation |-> 0,
             rosterAtSend |-> 0, incarnationAtSend |-> 0,
             unknown |-> FALSE,
             responseLost |-> FALSE, refusalStage |-> "None",
             refusalRoster |-> 0, refusalIncarnation |-> 0,
             refusedCurrent |-> FALSE]

\* Init is explicit privileged qualification of P0 for test enrollment.
\* Real enrollment must start closed and pass its own readiness protocol.
Init ==
    /\ gate = [c \in Clusters |->
        [stage |-> "Open", version |-> 1, epoch |-> 1, changes |-> 0,
         roster |-> 1, incarnation |-> 1, qualified |-> TRUE, recheck |-> FALSE,
         tail |-> 0, ledger |-> 0, cutoff |-> 0, barrier |-> 0,
         trust |-> 1, incident |-> FALSE, basis |-> NoBasis,
         certificate |-> 0, certificateTrust |-> 0,
         certificateRoster |-> 0, certificateIncarnation |-> 0,
         changeRoster |-> 0, changeIncarnation |-> 0,
         changeTrust |-> 0, abortFromStage |-> "None", changingEver |-> FALSE,
         abortAfterChanging |-> FALSE,
         abortVersion |-> 0, abortEpoch |-> 0, unknownAtAbort |-> FALSE]]
    /\ command = [a \in Attempts |->
        [prepared |-> FALSE, version |-> 0, epoch |-> 0, claim |-> 0,
         roster |-> 0, incarnation |-> 0]]
    /\ marker = [a \in Attempts |-> NoMarker]
    /\ worker = [a \in Attempts |-> [claim |-> 1, live |-> TRUE, permit |-> FALSE]]

\* Prepare captures one immutable command generation. Reopen never refreshes it.
\* Guard, target/body/route identity and budgets are preconditions outside here.
Prepare(a) ==
    LET c == ClusterOf[a] IN
    /\ ~command[a].prepared /\ gate[c].stage = "Open" /\ worker[a].live
    /\ gate[c].qualified
    /\ command' = [command EXCEPT ![a] =
        [prepared |-> TRUE, version |-> gate[c].version,
         epoch |-> gate[c].epoch, claim |-> worker[a].claim,
         roster |-> gate[c].roster, incarnation |-> gate[c].incarnation]]
    /\ UNCHANGED <<gate, marker, worker>>

\* CommitMarker abstracts the atomic may_have_been_sent + initial use journal
\* + hold/accounting commit. A marker alone grants no transport permission.
CommitMarker(a) ==
    LET c == ClusterOf[a] IN
    /\ command[a].prepared /\ marker[a].state = "Missing"
    /\ gate[c].stage = "Open"
    /\ command[a].version = gate[c].version /\ command[a].epoch = gate[c].epoch
    /\ worker[a].live /\ command[a].claim = worker[a].claim
    /\ gate[c].qualified
    /\ command[a].roster = gate[c].roster
    /\ command[a].incarnation = gate[c].incarnation
    /\ marker' = [marker EXCEPT ![a] = [NoMarker EXCEPT
        !.state = "Unused", !.number = gate[c].tail + 1,
        !.version = command[a].version, !.epoch = command[a].epoch,
        !.claim = command[a].claim, !.hold = TRUE,
        !.commitStage = gate[c].stage, !.commitVersion = gate[c].version,
        !.commitEpoch = gate[c].epoch, !.commitClaim = worker[a].claim,
        !.roster = command[a].roster, !.incarnation = command[a].incarnation,
        !.commitRoster = gate[c].roster, !.commitIncarnation = gate[c].incarnation,
        !.commitLive = worker[a].live]]
    /\ gate' = [gate EXCEPT ![c].tail = @ + 1, ![c].ledger = @ + 1]
    /\ UNCHANGED <<command, worker>>

\* Consume commits Unused -> UseAuthorized once. reply=FALSE represents lost
\* COMMIT response: durable use remains, while the caller receives no permit.
Consume(a, reply) ==
    LET c == ClusterOf[a] IN
    /\ marker[a].state = "Unused"
    /\ gate[c].stage = "Open"
    /\ marker[a].version = gate[c].version /\ marker[a].epoch = gate[c].epoch
    /\ worker[a].live /\ marker[a].claim = worker[a].claim
    /\ gate[c].qualified
    /\ marker[a].roster = gate[c].roster
    /\ marker[a].incarnation = gate[c].incarnation
    /\ marker' = [marker EXCEPT ![a].state = "UseAuthorized",
        ![a].grants = @ + 1, ![a].useStage = gate[c].stage,
        ![a].useVersion = gate[c].version, ![a].useEpoch = gate[c].epoch,
        ![a].useClaim = worker[a].claim, ![a].useLive = worker[a].live,
        ![a].useRoster = gate[c].roster, ![a].useIncarnation = gate[c].incarnation,
        ![a].responseLost = ~reply]
    /\ worker' = [worker EXCEPT ![a].permit = reply]
    /\ gate' = [gate EXCEPT ![c].ledger = @ + 1]
    /\ UNCHANGED command

\* Send is one trusted physical transport call consuming a fresh local permit.
\* Close, claim/roster change and a new incarnation do not fence an issued grant.
\* claimAtSend is a history observation, never an authorization condition.
\* Hidden HTTP retries/redirects are excluded and require separate runtime tests.
Send(a) ==
    /\ worker[a].permit
    /\ marker' = [marker EXCEPT ![a].sends = @ + 1,
        ![a].sendStage = gate[ClusterOf[a]].stage,
        ![a].claimAtSend = worker[a].claim,
        ![a].rosterAtSend = gate[ClusterOf[a]].roster,
        ![a].incarnationAtSend = gate[ClusterOf[a]].incarnation]
    /\ worker' = [worker EXCEPT ![a].permit = FALSE]
    /\ UNCHANGED <<gate, command>>

\* Complete assumes an exact independently verified B09 completion proof after
\* the only send, including absence of future sends. A receipt is not that proof.
Complete(a) ==
    /\ marker[a].sends = 1 /\ ~marker[a].complete /\ ~worker[a].permit
    /\ marker' = [marker EXCEPT ![a].complete = TRUE]
    /\ UNCHANGED <<gate, command, worker>>

\* Refuse is the separately authorized drainer's atomic permanent block. A
\* newer authoritative claim suffices at Open; lease expiry alone does not.
Refuse(a) ==
    LET c == ClusterOf[a] IN
    /\ marker[a].state = "Unused"
    /\ \/ gate[c].stage # "Open"
       \/ marker[a].version # gate[c].version
       \/ marker[a].epoch # gate[c].epoch
       \/ marker[a].claim < worker[a].claim
       \/ marker[a].roster # gate[c].roster
       \/ marker[a].incarnation # gate[c].incarnation
    /\ marker' = [marker EXCEPT ![a].state = "Refused", ![a].complete = TRUE,
        ![a].refusalStage = gate[c].stage,
        ![a].refusalRoster = gate[c].roster, ![a].refusalIncarnation = gate[c].incarnation,
        ![a].refusedCurrent = (gate[c].stage = "Open" /\
            marker[a].version = gate[c].version /\ marker[a].epoch = gate[c].epoch /\
            marker[a].claim = worker[a].claim /\
            marker[a].roster = gate[c].roster /\ marker[a].incarnation = gate[c].incarnation)]
    /\ gate' = [gate EXCEPT ![c].ledger = @ + 1]
    /\ UNCHANGED <<command, worker>>

\* ReplaceClaim abstracts a strictly newer claim, including the same holder
\* after restart. It cannot erase durable use or recover an old local permit.
ReplaceClaim(a) ==
    /\ worker[a].claim < MaxClaimEpoch
    /\ worker' = [worker EXCEPT ![a].claim = @ + 1, ![a].live = TRUE]
    /\ UNCHANGED <<gate, command, marker>>

\* Expire models the trusted lease result as a premise, without a clock model.
Expire(a) ==
    /\ worker[a].live
    /\ worker' = [worker EXCEPT ![a].live = FALSE]
    /\ UNCHANGED <<gate, command, marker>>

\* Restart loses process-local permission only; historical UseAuthorized never
\* becomes fresh authority. DB restore/rollback is outside this abstraction.
Restart(a) ==
    /\ worker[a].permit
    /\ worker' = [worker EXCEPT ![a].permit = FALSE]
    /\ UNCHANGED <<gate, command, marker>>

\* Close records the common parent barrier and committed marker cutoff. Store
\* actions cannot interleave inside it; this is an SQL implementation obligation.
Close(c) ==
    /\ gate[c].stage = "Open" /\ gate[c].changes < MaxChanges
    /\ ~gate[c].incident
    /\ gate' = [gate EXCEPT ![c].stage = "Quiescing", ![c].version = @ + 1,
        ![c].changes = @ + 1, ![c].cutoff = gate[c].tail,
        ![c].barrier = gate[c].version + 1, ![c].basis = NoBasis,
        ![c].changingEver = FALSE,
        ![c].certificate = 0, ![c].certificateTrust = 0]
    /\ UNCHANGED <<command, marker, worker>>

\* StartDrain advances only a closed procedure and preserves its first barrier.
StartDrain(c) ==
    /\ gate[c].stage = "Quiescing"
    /\ gate' = [gate EXCEPT ![c].stage = "Draining", ![c].version = @ + 1]
    /\ UNCHANGED <<command, marker, worker>>

Binding(c, purpose) ==
    [purpose |-> purpose, version |-> gate[c].version, epoch |-> gate[c].epoch,
     ledger |-> gate[c].ledger, trust |-> gate[c].trust,
     change |-> gate[c].changes, barrier |-> gate[c].barrier,
     roster |-> gate[c].roster, incarnation |-> gate[c].incarnation]

\* IssueBasis abstracts an independently established immutable proof, NEVER
\* caller-supplied profile_unchanged. ContinuityKnown is an environmental premise
\* for the entire interval; the unknown-continuity config permits no issuance.
IssueBasis(c, purpose) ==
    /\ gate[c].stage \in AbortStages /\ ~gate[c].incident /\ ContinuityKnown
    /\ purpose \in {"Abort", "Drain"}
    /\ gate[c].basis # Binding(c, purpose)
    /\ gate' = [gate EXCEPT ![c].basis = Binding(c, purpose)]
    /\ UNCHANGED <<command, marker, worker>>

AllComplete(c) ==
    \A a \in Attempts : (ClusterOf[a] = c /\ marker[a].state # "Missing")
                          => marker[a].complete

\* Certify needs BOTH complete late-set and external continuity. The output
\* certificate binds the new Drained version, not the input Draining version.
Certify(c) ==
    /\ gate[c].stage = "Draining" /\ AllComplete(c)
    /\ gate[c].basis = Binding(c, "Drain") /\ ~gate[c].incident
    /\ gate' = [gate EXCEPT ![c].stage = "Drained", ![c].version = @ + 1,
        ![c].certificate = gate[c].version + 1,
        ![c].certificateTrust = gate[c].trust,
        ![c].certificateRoster = gate[c].roster,
        ![c].certificateIncarnation = gate[c].incarnation]
    /\ UNCHANGED <<command, marker, worker>>

\* BeginChanging consumes only the current Drained certificate. Platform
\* mutations, readiness P1 and ordinary resume are separate future models.
BeginChanging(c) ==
    /\ gate[c].stage = "Drained" /\ ~gate[c].incident
    /\ gate[c].certificate = gate[c].version
    /\ gate[c].certificateTrust = gate[c].trust
    /\ gate[c].certificateRoster = gate[c].roster
    /\ gate[c].certificateIncarnation = gate[c].incarnation
    /\ gate' = [gate EXCEPT ![c].stage = "Changing", ![c].version = @ + 1,
        ![c].changeTrust = gate[c].trust, ![c].changingEver = TRUE,
        ![c].changeRoster = gate[c].roster, ![c].changeIncarnation = gate[c].incarnation]
    /\ UNCHANGED <<command, marker, worker>>

\* Abort may reopen unchanged P0 before Changing with unfinished authorized
\* requests. It creates fresh generations and retains every marker and hold.
Abort(c) ==
    /\ gate[c].stage \in AbortStages /\ ~gate[c].incident /\ ~gate[c].changingEver
    /\ gate[c].basis = Binding(c, "Abort")
    /\ gate' = [gate EXCEPT ![c].stage = "Open", ![c].version = @ + 1,
        ![c].epoch = @ + 1, ![c].abortVersion = gate[c].version,
        ![c].abortEpoch = gate[c].epoch,
        ![c].unknownAtAbort = (\E a \in Attempts : ClusterOf[a] = c /\
            marker[a].state = "UseAuthorized" /\ ~marker[a].complete),
        ![c].abortFromStage = gate[c].stage,
        ![c].abortAfterChanging = gate[c].changingEver,
        ![c].basis = NoBasis, ![c].certificate = 0, ![c].certificateTrust = 0]
    /\ UNCHANGED <<command, marker, worker>>

\* InvalidateTrust makes already issued proof/certificate metadata stale.
InvalidateTrust(c) ==
    /\ gate[c].trust < MaxTrustEpoch
    /\ gate' = [gate EXCEPT ![c].trust = @ + 1]
    /\ UNCHANGED <<command, marker, worker>>

\* Incident includes detected UID/TLS/incarnation mismatch (K22), preserving all
\* late requests. Detection and authenticated platform authority are premises.
\* Undetected profile drift and detector completeness are not proved here.
Incident(c) ==
    /\ ~gate[c].incident
    /\ gate' = [gate EXCEPT ![c].incident = TRUE, ![c].stage = "Suspended",
        ![c].version = @ + 1, ![c].qualified = FALSE, ![c].recheck = TRUE]
    /\ UNCHANGED <<command, marker, worker>>

\* ChangeRoster is K23's platform-authorized light path: same apiserver instances
\* and no restart are external premises. It shares the atomic parent boundary
\* with consume. Proof bindings become stale; issued local permits survive.
ChangeRoster(c) ==
    /\ gate[c].roster < MaxRosterVersion /\ ~gate[c].incident
    /\ gate' = [gate EXCEPT ![c].roster = @ + 1]
    /\ UNCHANGED <<command, marker, worker>>

\* AnnounceGeneration is K22's authenticated restoration/clone declaration.
\* It closes the current gate without qualification/resume and invalidates all
\* active bindings (recheck). Unused is refused atomically; UseAuthorized and
\* historical physical completion remain, with a separate UNKNOWN classification.
\* This is not detection of unannounced restore, permit revocation or completion.
AnnounceGeneration(c) ==
    /\ gate[c].incarnation < MaxClusterGeneration
    /\ ~(\E a \in Attempts : ClusterOf[a] = c /\ worker[a].permit)
    /\ gate' = [gate EXCEPT ![c].incarnation = @ + 1,
        ![c].stage = IF gate[c].incident THEN "Suspended" ELSE "Closed",
        ![c].version = @ + 1, ![c].qualified = FALSE, ![c].recheck = TRUE,
        ![c].ledger = @ + Cardinality({a \in Attempts : ClusterOf[a] = c /\ marker[a].state = "Unused"}),
        ![c].basis = NoBasis, ![c].certificate = 0, ![c].certificateTrust = 0]
    /\ marker' = [a \in Attempts |->
        IF ClusterOf[a] = c THEN
            IF marker[a].state = "Unused" THEN
                [marker[a] EXCEPT !.state = "Refused", !.complete = TRUE,
                    !.refusalRoster = gate[c].roster, !.refusalIncarnation = gate[c].incarnation + 1,
                    !.refusalStage = IF gate[c].incident THEN "Suspended" ELSE "Closed"]
            ELSE IF marker[a].state = "UseAuthorized" THEN
                [marker[a] EXCEPT !.unknown = TRUE]
            ELSE marker[a]
        ELSE marker[a]]
    /\ UNCHANGED <<command, worker>>

Next ==
    \/ \E a \in Attempts : Prepare(a) \/ CommitMarker(a) \/ Send(a) \/ Complete(a)
         \/ Refuse(a) \/ ReplaceClaim(a) \/ Expire(a) \/ Restart(a)
         \/ (\E reply \in BOOLEAN : Consume(a, reply))
    \/ \E c \in Clusters : Close(c) \/ StartDrain(c) \/ Certify(c)
         \/ BeginChanging(c) \/ Abort(c) \/ InvalidateTrust(c) \/ Incident(c)
         \/ ChangeRoster(c) \/ AnnounceGeneration(c)
         \/ (\E purpose \in {"Abort", "Drain"} : IssueBasis(c, purpose))

Spec == Init /\ [][Next]_vars

\* ProjectionRegression is privileged fault injection used only by the separate
\* corruption config: committed Changing history survives a regressed snapshot.
\* It is not a legal runtime lifecycle transition or an accepted recovery path.
ProjectionRegression(c) ==
    /\ gate[c].stage = "Changing"
    /\ gate' = [gate EXCEPT ![c].stage = "Drained", ![c].version = @ + 1]
    /\ UNCHANGED <<command, marker, worker>>
CorruptionSpec == Init /\ [][Next \/ (\E c \in Clusters : ProjectionRegression(c))]_vars

TypeOK ==
    /\ DOMAIN gate = Clusters /\ DOMAIN command = Attempts
    /\ DOMAIN marker = Attempts /\ DOMAIN worker = Attempts
    /\ \A c \in Clusters :
        /\ gate[c].stage \in Stages /\ gate[c].version \in 1..(6*MaxChanges+MaxClusterGeneration+1)
        /\ gate[c].roster \in 1..MaxRosterVersion
        /\ gate[c].incarnation \in 1..MaxClusterGeneration
        /\ gate[c].qualified \in BOOLEAN /\ gate[c].recheck \in BOOLEAN
        /\ gate[c].epoch \in 1..(MaxChanges+1)
        /\ gate[c].changes \in 0..MaxChanges
        /\ gate[c].trust \in 1..MaxTrustEpoch /\ gate[c].incident \in BOOLEAN
        /\ gate[c].tail \in 0..Cardinality(Attempts)
        /\ gate[c].ledger \in 0..(2*Cardinality(Attempts))
    /\ \A a \in Attempts :
        /\ marker[a].state \in UseStates /\ marker[a].grants \in 0..2
        /\ marker[a].sends \in 0..2 /\ marker[a].hold \in BOOLEAN
        /\ marker[a].claimAtSend \in 0..MaxClaimEpoch
        /\ marker[a].roster \in 0..MaxRosterVersion
        /\ marker[a].incarnation \in 0..MaxClusterGeneration
        /\ marker[a].rosterAtSend \in 0..MaxRosterVersion
        /\ marker[a].incarnationAtSend \in 0..MaxClusterGeneration
        /\ marker[a].refusalRoster \in 0..MaxRosterVersion
        /\ marker[a].refusalIncarnation \in 0..MaxClusterGeneration
        /\ marker[a].unknown \in BOOLEAN
        /\ marker[a].complete \in BOOLEAN /\ worker[a].permit \in BOOLEAN
        /\ worker[a].live \in BOOLEAN /\ worker[a].claim \in 1..MaxClaimEpoch

\* Safety is per physical request. New same-Effect attempts are not modeled.
NoBlindRedispatch == \A a \in Attempts : marker[a].sends <= 1 /\
                        marker[a].sends <= marker[a].grants
SingleUse == \A a \in Attempts : marker[a].grants <= 1
RefusedNeverAuthorized == \A a \in Attempts : marker[a].state = "Refused"
                            => (marker[a].grants = 0 /\ marker[a].sends = 0)
CommitRequiresOpen == \A a \in Attempts : marker[a].number > 0 =>
    /\ marker[a].commitStage = "Open"
    /\ marker[a].commitVersion = marker[a].version
    /\ marker[a].commitEpoch = marker[a].epoch
    /\ marker[a].commitClaim = marker[a].claim /\ marker[a].commitLive
UseRequiresCurrentOpen == \A a \in Attempts : marker[a].grants > 0 =>
    /\ marker[a].useStage = "Open"
    /\ marker[a].useVersion = marker[a].version
    /\ marker[a].useEpoch = marker[a].epoch
    /\ marker[a].useClaim = marker[a].claim /\ marker[a].useLive
HoldsRetained == \A a \in Attempts : marker[a].number > 0 => marker[a].hold
ClosureComplete == \A a \in Attempts :
    gate[ClusterOf[a]].stage \in {"Quiescing", "Draining", "Drained", "Changing"}
      => marker[a].number <= gate[ClusterOf[a]].cutoff
ChangingNeedsCompletion == \A c \in Clusters : gate[c].stage = "Changing" => AllComplete(c)
IncidentStaysClosed == \A c \in Clusters : gate[c].incident => gate[c].stage = "Suspended"
AbortAdvancesGeneration == \A c \in Clusters : gate[c].abortVersion > 0 =>
    /\ gate[c].version > gate[c].abortVersion /\ gate[c].epoch > gate[c].abortEpoch
CurrentClaimNotRefused == \A a \in Attempts : ~marker[a].refusedCurrent
SupersededRefusalAvailable == \A a \in Attempts :
    (marker[a].state = "Unused" /\ marker[a].claim < worker[a].claim) => ENABLED Refuse(a)
ClosureHasOwnRequest == \A c \in Clusters :
    gate[c].stage \in ClosedStages => (gate[c].changes > 0 \/ gate[c].incident \/ gate[c].incarnation > 1)
AbortOnlyBeforeChanging == \A c \in Clusters :
    gate[c].abortFromStage = "None" \/ gate[c].abortFromStage \in AbortStages
ChangingUsesCurrentTrust == \A c \in Clusters :
    gate[c].stage = "Changing" => gate[c].changeTrust = gate[c].certificateTrust
NoChangeWithoutContinuity == ~ContinuityKnown =>
    \A c \in Clusters : gate[c].changes > 0 =>
        gate[c].stage \notin {"Open", "Drained", "Changing"}
NoAbortAfterChanging == \A c \in Clusters : ~gate[c].abortAfterChanging
LostReplyHasNoPermit == \A a \in Attempts : marker[a].responseLost => ~worker[a].permit

\* Registration checks inspect generations AT commit/consume/Changing, not the
\* current roster after those events: a later change cannot revoke an issued use.
CommitBindsRegistration == \A a \in Attempts : marker[a].number > 0 =>
    marker[a].roster = marker[a].commitRoster /\ marker[a].incarnation = marker[a].commitIncarnation
UseBindsRegistration == \A a \in Attempts : marker[a].grants > 0 =>
    marker[a].roster = marker[a].useRoster /\ marker[a].incarnation = marker[a].useIncarnation
InvalidatedRegistrationRefusalAvailable == \A a \in Attempts :
    (marker[a].state = "Unused" /\ (marker[a].roster # gate[ClusterOf[a]].roster \/
        marker[a].incarnation # gate[ClusterOf[a]].incarnation)) => ENABLED Refuse(a)
ChangingBindsRegistration == \A c \in Clusters : gate[c].stage = "Changing" =>
    gate[c].changeRoster = gate[c].certificateRoster /\
    gate[c].changeIncarnation = gate[c].certificateIncarnation
NewGenerationNeedsQualification == \A c \in Clusters : gate[c].incarnation > 1 =>
    gate[c].stage \in {"Closed", "Suspended"} /\ ~gate[c].qualified /\ gate[c].recheck
OldGenerationUnusedRetired == \A a \in Attempts :
    (marker[a].number > 0 /\ marker[a].incarnation < gate[ClusterOf[a]].incarnation) => marker[a].state # "Unused"
ConsumedGenerationUnknown == \A a \in Attempts :
    (marker[a].grants > 0 /\ marker[a].incarnation < gate[ClusterOf[a]].incarnation) => marker[a].unknown
UnknownRequiresNewGeneration == \A a \in Attempts : marker[a].unknown =>
    marker[a].state = "UseAuthorized" /\ marker[a].incarnation < gate[ClusterOf[a]].incarnation

\* Intentionally false reachability probes, checked separately from safety.
\* Their counterexamples demonstrate reachable late I/O, lost replies and abort
\* with unfinished requests; they are expected witnesses, not protocol bugs.
NoLateSend == \A a \in Attempts : marker[a].sends > 0 => marker[a].sendStage = "Open"
NoSendAfterSupersession == \A a \in Attempts : marker[a].sends > 0 =>
    marker[a].claimAtSend = marker[a].claim
NoLostConsumeReply == \A a \in Attempts : ~marker[a].responseLost
NoAbortWithUnknown == \A c \in Clusters : ~gate[c].unknownAtAbort
NoOpenFailoverRefusal == \A a \in Attempts :
    ~(marker[a].state = "Refused" /\ marker[a].refusalStage = "Open" /\
      marker[a].claim < worker[a].claim)
NoSendAfterRoster == \A a \in Attempts : marker[a].sends > 0 =>
    marker[a].rosterAtSend = marker[a].roster
NoSendAfterGeneration == \A a \in Attempts : marker[a].sends > 0 =>
    marker[a].incarnationAtSend = marker[a].incarnation
NoOpenRosterRefusal == \A a \in Attempts :
    ~(marker[a].state = "Refused" /\ marker[a].refusalStage = "Open" /\
      marker[a].roster < marker[a].refusalRoster /\ marker[a].claim = worker[a].claim)
NoMixedGenerationStates == \A c \in Clusters :
    ~((\E a \in Attempts : ClusterOf[a] = c /\ marker[a].state = "Refused" /\
        marker[a].incarnation < gate[c].incarnation /\ marker[a].refusalIncarnation = gate[c].incarnation) /\
      (\E b \in Attempts : ClusterOf[b] = c /\ marker[b].state = "UseAuthorized" /\ marker[b].unknown))
NoStaleRosterCertificate == \A c \in Clusters :
    ~(gate[c].stage = "Drained" /\ gate[c].certificateRoster < gate[c].roster)
\* Reverse-order probes for discrimination controls: changing registration AFTER
\* a send remains reachable even when a control forbids changing with a permit.
NoRosterAfterSend == \A a \in Attempts :
    ~(marker[a].sends > 0 /\ marker[a].rosterAtSend < gate[ClusterOf[a]].roster)
NoGenerationAfterSend == \A a \in Attempts :
    ~(marker[a].sends > 0 /\ marker[a].incarnationAtSend < gate[ClusterOf[a]].incarnation)
=============================================================================
