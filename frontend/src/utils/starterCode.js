// Generic, always-valid starter boilerplate per language - a LeetCode-style
// function stub (no main, no stdin/stdout), matching the backend's own
// deterministic fallback problem (judge.FALLBACK_SPEC: sum of two numbers).
// Used only if a generated problem somehow arrives with no (or an unusably
// short) starter_code from the backend, so the editor is never truly blank.
const FALLBACK_STARTERS = {
  Python: `def sumOfTwoNumbers(a, b):
    # TODO: write your code here
    return 0
`,
  C: `#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int sumOfTwoNumbers(int a, int b) {
    // TODO: write your code here
    return 0;
}
`,
  'C++': `#include <vector>
#include <string>
using namespace std;

class Solution {
public:
    int sumOfTwoNumbers(int a, int b) {
        // TODO: write your code here
        return 0;
    }
};
`,
  Java: `class Solution {
    public int sumOfTwoNumbers(int a, int b) {
        // TODO: write your code here
        return 0;
    }
}
`,
}

const MIN_USABLE_LENGTH = 15

export function starterCodeFor(language, fromServer) {
  const trimmed = (fromServer || '').trim()
  if (trimmed.length >= MIN_USABLE_LENGTH) return fromServer
  return FALLBACK_STARTERS[language] || ''
}
