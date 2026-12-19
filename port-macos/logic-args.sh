# Sourced from build/tree: sets `logic` to the options that name the logic's libraries.
logic=(--logic-hashes ../logic-hashes)
while read -r _ name folder; do logic+=(--logic "$name=$folder"); done < <(grep ^FOLDER ../logic.txt)
