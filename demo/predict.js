// Browser version of src/serving/inference.py: encode one customer, then walk the XGBoost trees.
(function (root) {
  const BINARY_MAP = {
    gender: { Female: 0, Male: 1 },
    Partner: { No: 0, Yes: 1 },
    Dependents: { No: 0, Yes: 1 },
    PhoneService: { No: 0, Yes: 1 },
    PaperlessBilling: { No: 0, Yes: 1 },
  };

  function encode(customer, features) {
    return features.map(function (name) {
      if (name in BINARY_MAP) return BINARY_MAP[name][customer[name]];
      if (name in customer) return Number(customer[name]);
      // One-hot column, named "<field>_<category>"
      const split = name.indexOf("_");
      return customer[name.slice(0, split)] === name.slice(split + 1) ? 1 : 0;
    });
  }

  // Returns the churn probability. XGBoost works in 32-bit floats, hence Math.fround.
  function predictProbability(customer, model) {
    const x = encode(customer, model.features).map(Math.fround);
    let margin = Math.fround(model.base_margin);
    for (const tree of model.trees) {
      let node = 0;
      while (tree.left[node] !== -1) {
        node = x[tree.feature[node]] < Math.fround(tree.value[node])
          ? tree.left[node]
          : tree.right[node];
      }
      margin = Math.fround(margin + Math.fround(tree.value[node]));
    }
    return 1 / (1 + Math.exp(-margin));
  }

  const api = { encode: encode, predictProbability: predictProbability };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.ChurnModel = api;
})(this);
