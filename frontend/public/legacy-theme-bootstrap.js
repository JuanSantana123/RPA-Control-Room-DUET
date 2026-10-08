(() => {
  const nextKey = "savannaz-theme";
  const oldKey = "duet-theme";
  const valid = (value) => value === "light" || value === "dark" || value === "system";
  if (!valid(localStorage.getItem(nextKey)) && valid(localStorage.getItem(oldKey))) {
    localStorage.setItem(nextKey, localStorage.getItem(oldKey));
    localStorage.removeItem(oldKey);
  }
})();
