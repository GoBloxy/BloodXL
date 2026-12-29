# Sorted, one-line fixture records with unquoted first field.
function advance(    rc) {
    rc = (getline right < "right.csv")
    if (rc < 0) exit 2
    more = rc
    key = substr(right, 1, index(right, ",") - 1)
}
BEGIN { FS = ","; advance(); advance() }
NR > 1 {
    while (more && ("k" key) < ("k" $1)) {
        print "added", key
        advance()
    }
    if (!more || key != $1) print "removed", $1
    else {
        if ($0 != right) print "changed", $1
        advance()
    }
}
END { while (more) { print "added", key; advance() } }
