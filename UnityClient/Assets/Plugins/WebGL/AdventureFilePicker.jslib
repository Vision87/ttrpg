mergeInto(LibraryManager.library, {
  OpenAdventurePdfPicker: function (gameObjectNamePtr, callbackMethodPtr) {
    var gameObjectName = UTF8ToString(gameObjectNamePtr);
    var callbackMethod = UTF8ToString(callbackMethodPtr);
    var input = document.createElement("input");
    input.type = "file";
    input.accept = ".pdf,application/pdf";
    input.style.position = "fixed";
    input.style.left = "0";
    input.style.top = "0";
    input.style.width = "1px";
    input.style.height = "1px";
    input.style.opacity = "0";
    document.body.appendChild(input);

    var removeInput = function () {
      if (input.parentNode) {
        input.parentNode.removeChild(input);
      }
    };
    input.onchange = function () {
      removeInput();
      if (!input.files || input.files.length === 0) {
        SendMessage(gameObjectName, callbackMethod, "cancelled:");
        return;
      }

      var file = input.files[0];
      if (file.size > 8 * 1024 * 1024) {
        SendMessage(
          gameObjectName,
          callbackMethod,
          "error:Adventure PDFs must be 8 MiB or smaller."
        );
        return;
      }

      var reader = new FileReader();
      reader.onload = function () {
        var bytes = new Uint8Array(reader.result);
        var binary = "";
        var chunkSize = 0x8000;
        for (var offset = 0; offset < bytes.length; offset += chunkSize) {
          var chunk = bytes.subarray(
            offset,
            Math.min(offset + chunkSize, bytes.length)
          );
          binary += String.fromCharCode.apply(null, chunk);
        }
        SendMessage(gameObjectName, callbackMethod, btoa(binary));
      };
      reader.onerror = function () {
        SendMessage(gameObjectName, callbackMethod, "error:Unable to read the PDF file.");
      };
      reader.readAsArrayBuffer(file);
    };
    input.oncancel = function () {
      removeInput();
      SendMessage(gameObjectName, callbackMethod, "cancelled:");
    };
    try {
      if (typeof input.showPicker === "function") {
        input.showPicker();
      } else {
        input.click();
      }
    } catch (error) {
      removeInput();
      SendMessage(
        gameObjectName,
        callbackMethod,
        "error:Unable to open the PDF picker."
      );
    }
  }
});
