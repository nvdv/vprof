'use strict';

module.exports = [
  {
    ignores: ['vprof/ui/vprof_min.js'],
  },
  {
    files: ['vprof/ui/**/*.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'commonjs',
      globals: {
        clearInterval: 'readonly',
        document: 'readonly',
        setInterval: 'readonly',
        window: 'readonly',
      },
    },
    rules: {
      'camelcase': ['error', {'properties': 'never'}],
      'curly': 'error',
      'comma-spacing': ['error', {'before': false, 'after': true}],
      'eqeqeq': 'error',
      'indent': ['error', 2],
      'linebreak-style': ['error', 'unix'],
      'no-cond-assign': ['error', 'always'],
      'no-dupe-keys': 'error',
      'no-duplicate-case': 'error',
      'no-redeclare': 'error',
      'no-undef': 'error',
      'no-unreachable': 'error',
      'no-unused-vars': ['error', {'argsIgnorePattern': '^_'}],
      'strict': ['error', 'global'],
      'semi': 'error',
      'use-isnan': 'error',
      'valid-typeof': 'error',
      'max-len': ['error', 80, {'ignoreComments': true}],
    },
  },
  {
    files: ['vprof/ui/__tests__/**/*.js'],
    languageOptions: {
      globals: {
        __dirname: 'readonly',
        global: 'readonly',
      },
    },
  },
];
