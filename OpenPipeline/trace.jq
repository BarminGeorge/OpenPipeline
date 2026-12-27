# Read only the fixed event schema, even for an imported or damaged journal.
def event:
  select(test("^[1-9][0-9]{0,9} [0-9]{1,11} [0-9]{1,9} (brief|show|contract|claim|verify|proof|plan-check|stage|review|release|human|pr-human|fail|block|done|merge|resume|promote) (unknown|author|reviewer|planner|fixer|finalizer|escalator|merge) (none|ready|review|fix|approved|epic-final|rework|escalated) [0-9]{1,3} [0-9]{1,9} (-|[0-9a-f]{40}|[0-9a-f]{64})$"))
  | split(" ") | {issue:(.[0]|tonumber), at:(.[1]|tonumber), seconds:(.[2]|tonumber),
      action:.[3],role:.[4],stage:.[5],exit:(.[6]|tonumber),gh:(.[7]|tonumber),revision:.[8]};

def terminal: .exit==0 and (.action | IN("stage","review","release","human","pr-human","fail","block","done","merge"));
def analyze:
  sort_by(.at) | reduce .[] as $e (
    {issue:.[0].issue, completed:0, failures:0, gh:0, cli_seconds:0, fixes:0,
     repeat_reads:0, repeat_verify:0, missing_claim:0, handoff_seconds:[], events:[],
     role:"unknown", seen:[], claimed:false};
    if $e.role!="unknown" then .role=$e.role end
    | if $e.action=="brief" and .handoff then
        .handoff_seconds += [([0, $e.at-.handoff]|max)] | del(.handoff)
      end
    | if $e.action=="claim" and $e.exit==0 then .claimed=true end
    | if ($e.action|IN("brief","show","contract")) then
        if (.seen|index($e.action))!=null then .repeat_reads+=1 end | .seen+=[$e.action]
      end
    | if $e.action=="verify" and $e.revision!="-" then
        if .sha==$e.revision then .repeat_verify+=1 end | .sha=$e.revision
      end
    | .gh+=$e.gh | .cli_seconds+=$e.seconds
    | if $e.exit!=0 then .failures+=1 end
    | .events+=[($e | del(.revision)) + {role:.role}]
    | if ($e|terminal) then
        .completed+=1
        | if $e.stage=="fix" then .fixes+=1 end
        | if ($e.action|IN("stage","review")) then
            .handoff=($e.at+$e.seconds)
            | if (.role|IN("author","reviewer","fixer")) and (.claimed|not) then .missing_claim+=1 end
          else del(.handoff) end
        | .role="unknown" | .claimed=false | .seen=[] | del(.sha)
      end
  ) | del(.role,.seen,.claimed,.sha,.handoff);

def markdown:
  "### OpenPipeline · #" + (.issue|tostring) + "\n" +
  "Вызовы gh: \(.gh) · CLI: \(.cli_seconds) с · Ошибки CLI: \(.failures) · Раунды правок: \(.fixes)\n\n" +
  "Повторы чтения: \(.repeat_reads) · Verify на том же HEAD: \(.repeat_verify) · Переходы без видимого claim: \(.missing_claim)\n\n" +
  "<details><summary>Последние события CLI (до 40)</summary>\n\n" +
  "| UTC | Роль | Действие | Секунды | Код | gh |\n|---|---|---|---:|---:|---:|\n" +
  ([.events[-40:][] | "| \(.at|todate) | \(.role) | \(.action) \(if .stage=="none" then "" else .stage end) | \(.seconds) | \(.exit) | \(.gh) |"]|join("\n")) +
  "\n\n</details>";

[inputs | event] | group_by(.issue) | map(analyze)
| if $mode=="aggregate" then
    {completed:([.[].completed]|add//0),issues:length,gh:([.[].gh]|add//0),
     failures:([.[].failures]|add//0),fixes:([.[].fixes]|add//0),
     repeat_verify:([.[].repeat_verify]|add//0),repeat_reads:([.[].repeat_reads]|add//0),
     missing_claim:([.[].missing_claim]|add//0),max_handoff_seconds:([.[].handoff_seconds[]]|max),
     tasks:map(del(.events))}
  elif length!=1 then error("invalid trace")
  elif $mode=="markdown" then .[0]|markdown
  else .[0] end
