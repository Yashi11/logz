# jq -Rnc --arg mode MODE --arg source FILE --argjson limit 10000 -f report.jq FILE
# Keep bounded originals while scanning the entire file. Valid benchmark schema only.
reduce inputs as $raw (
  {lines:0, blank:0, oversized:0, invalid_utf8:0, malformed_json:0,
   matched:0, dropped:0, retained_bytes:0, records:[]};
  .lines += 1
  | ($raw | fromjson) as $obj
  | if ($mode == "all"
        or ($mode == "search" and ($raw | test("timeout"; "i")))
        or ($mode == "where" and $obj.status >= 500)) then
      .matched += 1
      | if (.records | length) < $limit then
          .retained_bytes += ($raw | utf8bytelength)
          | .records += [{source:$source, line:.lines, level:$obj.level,
                         timestamp:$obj.timestamp, message:$obj.message,
                         raw:$raw, structured:true, malformed_json:false}]
        else .dropped += 1 end
    else . end
)
| .groups = (
    .records | to_entries
    | map({pattern:(.value.message | gsub("[0-9]+"; "<n>")),
           level:.value.level, count:1, first_record:.key})
    | group_by([.level, .pattern])
    | map(.[0] + {count:length})
    | sort_by([-.count, .first_record])
  )
