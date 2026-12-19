# The caller reviews this local JSON before post_node_api.sh injects the session IDs.
{
  connectionId: "__INJECT__", operationId: "__INJECT__",
  projectId: $pid, wbsId: $wbsId, addNodes: [], updateNodes: []
} +
if $activity == "CREATE" then
  ($ARGS.named.pre // "") as $prev |
  (if $prev == "" and $ARGS.named.preIndex == null then 0 else $ARGS.named.preIndex end) as $index |
  if ($prev | type) != "string" or $prev == "0" or
     ($index | type) != "number" or $index < 0 or ($index | floor) != $index or
     ($prev == "" and $index != 0)
  then error("Invalid previous sibling or index")
  else
  {activityType: $activity, addNodes: [{
    id: $nodeId,
    data: {id: $nodeId, title: $ARGS.named.title, type: "TASK", preference: {expanded: false}},
    parentId: $ARGS.named.parentId, preSiblingId: (if $prev == "" then null else $prev end),
    preSiblingIndex: $index, addNodesBelowBlankLine: false, fields: ["title"]
  }]}
  end
elif $activity == "CONVERT_TYPE" then
  (if $ARGS.named | has("plannedDuration") then $ARGS.named.plannedDuration else 0 end) as $duration |
  if ($duration | type) != "number" or $duration < 0 or ($duration | floor) != $duration
  then error("Invalid plannedDuration")
  else {activityType: $activity, updateNodes: [{id: $nodeId, newFieldValueMap: {plannedDuration: $duration}}]}
  end
elif $activity == "UPDATE_PROPERTY" then
  ($ARGS.named | del(.activity, .nodeId, .pid, .wbsId)) as $changes |
  if ($changes | length) == 0 or ($changes | keys - ["status", "progress"] | length) != 0 or
     (($changes | has("status")) and (($changes.status | type) != "string" or ($changes.status | test("\\S") | not))) or
     (($changes | has("progress")) and (($changes.progress | type) != "number" or $changes.progress < 0 or $changes.progress > 100))
  then error("Invalid update fields")
  else {activityType: $activity, updateNodes: [{id: $nodeId, newFieldValueMap: $changes}]}
  end
else error("Unsupported activity") end
