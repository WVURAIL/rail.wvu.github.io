/* The search box on /moved/ ("Where did my page go?").

   Two ways to find a page, from one box:

     * Text that looks like an address (it holds "wvurail.org" or a slash) is
       looked up in every row of the address table, which the page carries as
       JSON in #moved-rows: [old, new], the old address without
       https://wvurail.org/ and the new one without the site's origin. A row
       that ends in * covers everything below it.
     * Any other text filters the tables to the old pages whose name holds it.

   The box is hidden in the HTML and shown here, so a visitor without
   JavaScript sees only the tables. The answer goes into a role="status"
   node, so a screen reader hears it. */
(function () {
   "use strict";

   var box = document.getElementById("moved-search");
   var query = document.getElementById("moved-query");
   var answer = document.getElementById("moved-answer");
   var store = document.getElementById("moved-rows");
   if (!box || !query || !answer || !store) { return; }

   var rows = JSON.parse(store.textContent);
   var lines = Array.prototype.slice.call(document.querySelectorAll(".moved-table tbody tr"));

   // One spelling for the several addresses of a page: no protocol, host,
   // query or fragment, no index or README file name, no trailing slash.
   function normal(address) {
      return address.trim().toLowerCase()
         .replace(/^[a-z]+:\/\//, "").replace(/^(www\.)?wvurail\.org\/?/, "").replace(/^\//, "")
         .replace(/[?#].*$/, "")
         .replace(/(^|\/)(index\.html?|index|readme\.html|readme\.md)$/, "$1")
         .replace(/\.html$/, "").replace(/\/$/, "");
   }

   function lookUp(address) {
      var wanted = normal(address), best = null, i, old;
      for (i = 0; i < rows.length; i += 1) {
         old = rows[i][0];
         if (old.slice(-1) === "*") {
            old = old.slice(0, -1).toLowerCase();
            if (wanted.indexOf(old) === 0 && (!best || old.length > best.length)) {
               best = { length: old.length, to: rows[i][1] };
            }
         } else if (normal(old) === wanted) {
            return rows[i][1];
         }
      }
      return best ? best.to : null;
   }

   function show(text, link) {
      answer.textContent = text;
      if (link) {
         var a = document.createElement("a");
         a.href = link;
         a.textContent = location.host + link;
         answer.appendChild(a);
      }
   }

   function update() {
      var text = query.value.trim(), shown = 0, to;
      var isAddress = /wvurail\.org|\//.test(text);
      lines.forEach(function (line) {
         var match = !text || isAddress || line.cells[0].textContent.toLowerCase().indexOf(text.toLowerCase()) !== -1;
         line.hidden = !match;
         if (match) { shown += 1; }
      });
      if (!text) { show(""); return; }
      if (isAddress) {
         to = lookUp(text);
         if (to) { show("That page is now at ", to); } else { show("That address is not in our list. Check the spelling, or write to us."); }
      } else {
         show(shown === 0 ? "No old page has that in its name." : shown + (shown === 1 ? " old page matches." : " old pages match."));
      }
   }

   box.hidden = false;
   query.addEventListener("input", update);
}());
