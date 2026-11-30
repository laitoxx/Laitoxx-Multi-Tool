import asyncio
import logging
import os
from datetime import datetime

try:
    from kreuzberg import extract_file

    HAS_KREUZBERG = True
except ImportError:
    HAS_KREUZBERG = False


try:
    import pyexiv2

    HAS_EXIV2 = True
except ImportError:
    HAS_EXIV2 = False


try:
    from tinytag import TinyTag

    HAS_TINYTAG = True
except ImportError:
    HAS_TINYTAG = False


try:
    import olefile

    HAS_OLEFILE = True
except ImportError:
    HAS_OLEFILE = False


try:
    from pdfid.pdfid import PDFiD

    HAS_PDFID = True
except ImportError:
    HAS_PDFID = False


try:
    from hachoir.metadata import extractMetadata
    from hachoir.parser import createParser

    HAS_HACHOIR = True
except ImportError:
    HAS_HACHOIR = False


try:
    import pefile

    HAS_PEFILE = True
except ImportError:
    HAS_PEFILE = False


try:
    import binwalk

    HAS_BINWALK = True
except ImportError:
    HAS_BINWALK = False


from .system_metadata import SystemMetadataMixin


class MetadataEngine(SystemMetadataMixin):
    def extract_metadata(self, filepath: str) -> dict:
        if not os.path.exists(filepath):
            return {"error": "File not found"}

        data = {
            "FilePath": filepath,
            "FileName": os.path.basename(filepath),
            "FileSize": os.path.getsize(filepath),
            "FileExtension": os.path.splitext(filepath)[1].lower(),
            "MD5": self._compute_hash(filepath, "md5"),
            "ExtractedWith": [],
        }

        mime = self.get_mime_type(filepath)
        data["MIMEType"] = mime


        if HAS_HACHOIR:
            try:
                parser = createParser(filepath)
                if parser:
                    metadata = extractMetadata(parser)
                    if metadata:
                        data["ExtractedWith"].append("Hachoir")
                        for line in metadata.exportPlaintext():
                            if ":" in line:
                                k, v = line.split(":", 1)
                                data[f"Hachoir:{k.strip()}"] = v.strip()
            except Exception as e:
                logging.debug(f"Hachoir failed for {filepath}: {e}")


        if HAS_EXIV2 and mime.startswith("image/"):
            try:
                with pyexiv2.Image(filepath) as img:
                    data["ExtractedWith"].append("pyexiv2(EXIF)")
                    exif = img.read_exif()
                    if exif:
                        data.update(exif)
                    xmp = img.read_xmp()
                    if xmp:
                        data.update(xmp)
                    iptc = img.read_iptc()
                    if iptc:
                        data.update(iptc)
            except Exception as e:
                logging.debug(f"pyexiv2 failed for {filepath}: {e}")


        if HAS_TINYTAG and (mime.startswith("audio/") or mime.startswith("video/")):
            try:
                tag = TinyTag.get(filepath)
                if tag:
                    data["ExtractedWith"].append("TinyTag")
                    for k, v in tag.as_dict().items():
                        if v is not None:
                            data[f"Media:{k.capitalize()}"] = v
            except Exception:
                pass


            try:
                import mutagen

                mutagen_file = mutagen.File(filepath)
                if mutagen_file is not None:
                    if "Mutagen" not in data["ExtractedWith"]:
                        data["ExtractedWith"].append("Mutagen")
                    for k, v in mutagen_file.items():

                        data[f"Mutagen:{k}"] = str(v)
            except Exception:
                pass


        is_office = mime in [
            "application/msword",
            "application/vnd.ms-excel",
            "application/vnd.ms-powerpoint",
        ]
        if HAS_OLEFILE and (is_office or data["FileExtension"] in [".doc", ".xls", ".ppt"]):
            if olefile.isOleFile(filepath):
                try:
                    with olefile.OleFileIO(filepath) as ole:
                        meta = ole.get_metadata()
                        data["ExtractedWith"].append("olefile")
                        for prop in meta.SUMMARY_ATTRIBS + meta.DOCSUM_ATTRIBS:
                            val = getattr(meta, prop, None)
                            if val:
                                data[f"Office:{prop}"] = str(val)
                except Exception:
                    pass


                try:
                    from oletools.oleid import OleID

                    oid = OleID(filepath)
                    indicators = oid.check()
                    data["ExtractedWith"].append("oleid")
                    for ind in indicators:
                        data[f"OleID:{ind.name}"] = f"{ind.value} (Risk: {ind.risk})"
                except Exception as e:
                    logging.debug(f"oleid failed: {e}")


        if HAS_PEFILE and (data["FileExtension"] in [".exe", ".dll", ".sys"]):
            try:
                pe = pefile.PE(filepath)
                data["ExtractedWith"].append("pefile")
                data["PE:Machine"] = hex(pe.FILE_HEADER.Machine)
                data["PE:TimeDateStamp"] = datetime.fromtimestamp(pe.FILE_HEADER.TimeDateStamp).isoformat()
                data["PE:NumberOfSections"] = pe.FILE_HEADER.NumberOfSections
                data["PE:Imphash"] = pe.get_imphash()


                data["PE:LinkerVersion"] = (
                    f"{pe.OPTIONAL_HEADER.MajorLinkerVersion}.{pe.OPTIONAL_HEADER.MinorLinkerVersion}"
                )


                if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
                    dlls = [entry.dll.decode("utf-8", "ignore") for entry in pe.DIRECTORY_ENTRY_IMPORT if entry.dll]
                    data["PE:ImportedDLLs"] = ", ".join(dlls)


                if hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
                    exports = [
                        exp.name.decode("utf-8", "ignore") for exp in pe.DIRECTORY_ENTRY_EXPORT.symbols if exp.name
                    ]
                    data["PE:ExportedFunctionsCount"] = len(exports)
            except Exception:
                pass


        if HAS_BINWALK:
            try:


                modules = binwalk.scan(filepath, signature=True, quiet=True)
                if modules:
                    data["ExtractedWith"].append("binwalk")
                    binwalk_findings = []
                    for module in modules:
                        for result in module.results:
                            binwalk_findings.append(f"{result.offset}: {result.description}")
                    if len(binwalk_findings) > 1:
                        data["Binwalk:Steganography/Embedded"] = " | ".join(binwalk_findings)
            except Exception as e:
                logging.debug(f"Binwalk failed for {filepath}: {e}")


        self._extract_os_attributes(filepath, data)


        if HAS_KREUZBERG and not mime.startswith("image/"):
            try:

                async def run_kreuzberg():
                    return await extract_file(filepath)

                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)

                if not loop.is_running():
                    result = loop.run_until_complete(run_kreuzberg())
                    if result:
                        data["ExtractedWith"].append("Kreuzberg")
                        data["Kreuzberg:Mime"] = result.mime_type
                        if result.content:
                            data["Kreuzberg:TextPreview"] = result.content[:200] + "..."
            except Exception as e:
                logging.debug(f"Kreuzberg failed for {filepath}: {e}")


        if HAS_PDFID and filepath.lower().endswith(".pdf"):
            try:
                res = PDFiD(filepath)
                pdfid_data = {}
                for node in res.documentElement.getElementsByTagName("Keyword"):
                    name = node.getAttribute("Name")
                    count = int(node.getAttribute("Count"))
                    pdfid_data[name] = count

                if pdfid_data:
                    data["ExtractedWith"].append("PDFiD")
                    for k, v in pdfid_data.items():
                        data[f"PDFiD:{k}"] = v
            except Exception as e:
                logging.debug(f"PDFiD failed for {filepath}: {e}")

        return data


engine_instance = MetadataEngine()
