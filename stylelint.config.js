export default {
  extends: ["stylelint-config-standard-scss"],
  ignoreFiles: ["app/static/dist/**", "node_modules/**"],
  rules: {
    "color-function-notation": null,
    "scss/at-import-partial-extension": null,
    "scss/dollar-variable-empty-line-before": null,
    "selector-class-pattern": null,
  },
};
