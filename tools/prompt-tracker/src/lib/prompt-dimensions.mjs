// Keep the question's intended target separate from the answer's reviewed verdict.
export function promptDimensions(prompt) {
  return {
    persona: (prompt?.persona ?? '').trim(),
    feature: (prompt?.feature ?? '').trim(),
    competitor: (prompt?.competitor ?? '').trim(),
    subjectProduct: (prompt?.subjectProduct ?? '').trim(),
  };
}
