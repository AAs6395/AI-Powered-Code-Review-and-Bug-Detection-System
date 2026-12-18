import React from "react";

export function ProfileBioWidget({ htmlBio }: { htmlBio: string }) {
  return <div dangerouslySetInnerHTML={{ __html: htmlBio }} />;
}

export function runUnsafeFormula(expr: string) {
  return eval(expr);
}
