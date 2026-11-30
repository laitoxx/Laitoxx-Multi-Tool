# ruff: noqa: F405

from .gui_window_context import *  # noqa: F403


class MetadataViewerWindowMixin3:
    def _export_report(self):
        # I import the GUI exporter lazily because this window is the only Qt surface in the metadata package.
        from laitoxx.interfaces.gui.report_export import export_report
        from laitoxx.interfaces.gui.window_reports import metadata_report

        export_report(self, lambda: metadata_report(self))

    def _export_to_graph(self):
        from PyQt6.QtWidgets import QApplication

        main_win = None
        for widget in QApplication.topLevelWidgets():
            if hasattr(widget, "_open_graph_editor"):
                main_win = widget
                break

        if not main_win:
            QMessageBox.warning(self, "Error", "Cannot find main window to launch Graph Editor.")
            return

        main_win._open_graph_editor()
        graph_win = main_win._graph_editor_window
        if not graph_win or not hasattr(graph_win, "_graph"):
            QMessageBox.warning(self, "Error", "Graph Editor could not be initialized.")
            return

        added_files = 0
        added_edges = 0


        author_nodes = {}
        software_nodes = {}


        self.lbl_status.setText("Exporting to Graph Editor...")

        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            filepath = item.data(Qt.ItemDataRole.UserRole)


            data = engine_instance.extract_metadata(filepath)
            if "error" in data:
                continue

            import uuid

            from laitoxx.shared.graph.model import Edge, Node


            file_node = Node(
                id=str(uuid.uuid4()),
                label=data.get("FileName", os.path.basename(filepath)),
                node_type="Document",
            )
            graph_win._graph.add_node(file_node)
            added_files += 1


            for key in ["Author", "Creator", "Producer", "OwnerName"]:
                val = data.get(key)
                if val:
                    val_str = str(val)
                    if val_str not in author_nodes:
                        author_node = Node(id=str(uuid.uuid4()), label=val_str, node_type="Person")
                        graph_win._graph.add_node(author_node)
                        author_nodes[val_str] = author_node
                    edge = Edge(
                        id=str(uuid.uuid4()),
                        source_id=author_nodes[val_str].id,
                        target_id=file_node.id,
                        label="created/edited",
                        edge_type="Connected",
                    )
                    graph_win._graph.add_edge(edge)
                    added_edges += 1


            for key in [
                "EXIF:Software",
                "Software",
                "Tika:creator",
                "Hachoir:Software",
            ]:
                val = data.get(key)
                if val:
                    val_str = str(val)
                    if val_str not in software_nodes:
                        software_node = Node(
                            id=str(uuid.uuid4()),
                            label=val_str,
                            node_type="Custom",
                            mermaid_shape="hexagon",
                        )
                        graph_win._graph.add_node(software_node)
                        software_nodes[val_str] = software_node
                    edge = Edge(
                        id=str(uuid.uuid4()),
                        source_id=file_node.id,
                        target_id=software_nodes[val_str].id,
                        label="created with",
                        edge_type="Connected",
                    )
                    graph_win._graph.add_edge(edge)
                    added_edges += 1

        graph_win._refresh_all()
        self.lbl_status.setText("Export complete.")
        QMessageBox.information(
            self,
            "Graph Export",
            f"Exported {added_files} files and {added_edges} relationships to Graph Editor!",
        )

    def _populate_location(self, data):
        from laitoxx.features.utilities.geo.exif_gps import gps_from_metadata, gps_from_path

        gps = gps_from_metadata(data)
        if gps is None and str(data.get("MIMEType", "")).startswith("image/") and self.current_filepath:
            gps = gps_from_path(self.current_filepath)
        if gps is None:
            if self.location_panel is not None:
                self.location_panel.cancel()
            self.location_header.setText(translator.get("geo_no_gps"))
            self.tabs.setTabEnabled(self.location_tab_index, False)
            return
        if self.location_panel is None:
            from laitoxx.interfaces.gui.location_map_panel import LocationMapPanel

            self.location_panel = LocationMapPanel()
            self.location_panel.update_theme(self.theme_data)
            self.location_layout.addWidget(self.location_panel, 1)
        details = [gps.get("timestamp", "")]
        if gps.get("altitude") is not None:
            details.append(translator.get("geo_altitude").format(value=gps["altitude"]))
        self.location_header.setText(
            translator.get("geo_photo_location").format(lat=f"{gps['latitude']:.6f}", lon=f"{gps['longitude']:.6f}")
            + ("  |  " + "  |  ".join(part for part in details if part) if any(details) else "")
        )
        self.tabs.setTabEnabled(self.location_tab_index, True)
        self.tabs.setTabText(self.location_tab_index, translator.get("geo_location_tab") + " (GPS)")
        self.location_panel.show_location(
            gps["latitude"], gps["longitude"], translator.get("geo_photo_marker"), details=" | ".join(part for part in details if part)
        )
