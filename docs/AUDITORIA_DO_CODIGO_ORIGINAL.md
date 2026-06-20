# Auditoria técnica do código original
Este arquivo registra o mapeamento estrutural do código desktop original usado como base da conversão web.
- Linhas analisadas: 11271
- Classes detectadas: 20
- Funções/métodos detectados: 261
- Blocos `CREATE TABLE` detectados: 19

## Classes e responsabilidades
### `LabelOrientation` — linha 351
Classe auxiliar de dados/configuração/compatibilidade.

### `PrinterType` — linha 357
Classe auxiliar de dados/configuração/compatibilidade.

### `CustomFormatter` — linha 363
Classe auxiliar de dados/configuração/compatibilidade.
Métodos principais:
- `format`

### `ZebraPrinterManager` — linha 464
Impressão/geração automática de etiquetas Zebra ZPL, detecção de impressora, TCP/IP, USB/driver, pré-visualização e fallback em arquivo.
Métodos principais:
- `__init__`
- `_detect_zebra_printers`
- `_get_printer_info`
- `_determine_orientation`
- `_generate_equipment_zpl`
- `_generate_inventory_zpl`
- `_send_to_printer_tcpip`
- `preview_zpl`
- `_check_printer_ready`
- `_send_to_printer`
- `_print_windows`
- `_print_linux`
- `_save_zpl_fallback`
- `_save_zpl_backup`
- `_sanitize_filename`
- `_zpl_text`
- `_zpl_code_value`
- `print_equipment_label_auto`
- `print_inventory_label_auto`
- `print_equipment_labels_batch`
- `test_printer_connection`
- `configure_label_size`

### `MergeManager` — linha 1009
Importação e merge de backup ZIP/JSON com validação SQLite, rollback, cópia de mídias, estratégia new_only/overwrite/smart.
Métodos principais:
- `__init__`
- `_create_pre_merge_backup`
- `_restore_from_pre_merge_backup`
- `_extract_warranty_block_from_backup`
- `show_merge_tool`
- `_select_backup_file`
- `_log_message`
- `_analyze_backup`
- `_execute_merge`
- `import_from_zip`
- `_validate_backup_db`
- `_add_new_data_only`
- `_perform_overwrite_merge`
- `_perform_smart_merge`
- `_show_merge_report`
- `_show_merge_report_zip`
- `_copy_backup_media`

### `AuditLogger` — linha 1930
Auditoria de ações, visualização de log e exportação CSV.
Métodos principais:
- `__init__`
- `_ensure_table`
- `log`
- `view_audit_log`
- `_export_audit_csv`

### `WarrantyResult` — linha 2314
Classe auxiliar de dados/configuração/compatibilidade.
Métodos principais:
- `to_dict`

### `ArtifactWriter` — linha 2327
Classe auxiliar de dados/configuração/compatibilidade.
Métodos principais:
- `save_report_and_html`

### `PlaywrightHelper` — linha 2375
Classe auxiliar de dados/configuração/compatibilidade.
Métodos principais:
- `_import_pw`
- `run`
- `build_browser`
- `build_context`
- `delay`
- `try_click_any`
- `take_screenshot`

### `WarrantyScraper` — linha 2446
Consulta/cache de garantia Dell/Lenovo e geração de evidências.
Métodos principais:
- `__init__`
- `_cache_key`
- `_get_cache`
- `_set_cache`
- `_fetch_with_retry`
- `_extract_dates_from_soup`
- `check_dell_warranty`
- `check_lenovo_warranty`
- `detect_manufacturer`
- `check_warranty`

### `AutoRepairSystem` — linha 3260
Reparo de banco, diretórios, permissões, templates e espelho.
Métodos principais:
- `__init__`
- `execute_comprehensive_repair`
- `_create_backup_before_repair`
- `_rollback_from_backup`
- `_repair_database`
- `_repair_directories`
- `_repair_permissions`
- `_repair_templates`
- `_repair_mirror`

### `MirrorManager` — linha 3558
Espelho automático/manual do banco e restauração.
Métodos principais:
- `__init__`
- `autosave_mirror`
- `create_mirror`
- `restore_from_mirror`

### `PermissionManager` — linha 3656
Login de técnico, permissões, assinatura e proteção do usuário Gabriel.
Métodos principais:
- `__init__`
- `_initialize_default_admin`
- `authenticate`
- `require_permission`
- `verify_technician_password`
- `select_technician_with_password`
- `show_permissions_manager`
- `_edit_gabriel_only`
- `_select_signature_file`

### `EquipmentStatus` — linha 4161
Classe auxiliar de dados/configuração/compatibilidade.

### `EquipmentData` — linha 4169
Classe auxiliar de dados/configuração/compatibilidade.

### `TechnicianData` — linha 4189
Classe auxiliar de dados/configuração/compatibilidade.

### `SystemConfig` — linha 4207
Classe auxiliar de dados/configuração/compatibilidade.

### `DependencyChecker` — linha 4229
Classe auxiliar de dados/configuração/compatibilidade.
Métodos principais:
- `__init__`
- `_check_dependencies`
- `get_status`
- `has_critical_missing`

### `ModernEquipmentControlApp` — linha 4321
Aplicação principal: telas, cadastro, consulta, estoque, relatórios, backup, importação DOCX, garantia, configurações.
Métodos principais:
- `__init__`
- `_check_network_path_async`
- `setup_base_directory`
- `_load_system_config`
- `_load_system_config_remaining`
- `configure_styles`
- `setup_database`
- `_migrate_database_schema`
- `load_locations`
- `load_custom_equipment_types`
- `load_default_assessments`
- `load_technicians_filter`
- `create_menu`
- `create_notebook`
- `setup_tabs`
- `setup_register_tab`
- `setup_query_tab`
- `setup_reports_tab`
- `setup_inventory_tab`
- `setup_outstock_tab`
- `load_outstock_movements`
- `export_outstock_csv`
- `show_data_verification`
- `restore_from_mirror`
- `_autosave_mirror`
- `save_equipment`
- `edit_equipment`
- `delete_equipment`
- `show_inventory_registration`
- `show_inventory_movement`
- `_get_most_used_location`
- `create_backup`
- `show_server_config_dialog`
- `test_server_connection`
- `print_selected_labels`
- `remove_template`
- `remove_bip_template`
- `select_laudo_template`
- `download_photo`
- `export_database`
- `import_database`
- `import_zip_backup`
- `restore_bkp_with_mirror`
- `validate_backup`
- `load_equipment_list`
- `select_all_equipments`
- `deselect_all_equipments`
- `on_date_filter_selected`
- `restore_backup`
- `_check_db_integrity`
- `add_new_location`
- `on_type_selected`
- `add_custom_equipment_type`
- `_sanitize_filename`
- `add_photos`
- `view_details`
- `clear_form`
- `load_equipments`
- `generate_report_from_selection`
- `generate_selected_reports`
- `generate_custom_pdf_report`
- `generate_custom_word_report`
- `generate_detailed_report`
- `generate_excel_report`
- `generate_pdf_report`
- `generate_bip_report`
- `show_custom_search`
- `generate_custom_excel_report`
- `add_inventory_photos`
- `load_inventory_items`
- `edit_inventory_item`
- `delete_inventory_item`
- `download_inventory_photo`
- `clear_inventory_filters`
- `print_zebra_label`
- `export_to_csv`
- `show_advanced_search`
- `manage_default_assessments`
- `manage_locations`
- `show_configuration_dialog`
- `test_zebra_printer`
- `test_zebra_printer_dialog`
- `show_printer_diagnostic`
- `generate_technical_report`
- `create_default_report`
- `replace_template_placeholders`
- `show_full_lifecycle_report`
- `generate_stock_out_report`
- `show_about`
- `show_dependency_status`
- `execute_system_repair`
- `run_initial_diagnosis`
- `on_closing`
- `load_template`
- `load_bip_template`
- `_compact_database`
- `_clear_image_cache`
- `clear_filters`
- `on_search_entry_change`
- `show_login_dialog`
- `get_photo_directory`
- `get_report_directory`
- `_open_file`
- `run`
- `_is_dell_or_lenovo`
- `update_warranty_button_visibility`
- `on_click_verify_warranty`
- `_apply_warranty_to_notes_and_db_safe`
- `import_laudos_from_docx`
- `parse_laudo_docx`
- `_extract_images_from_docx`
- `_show_import_results`

### `ComodatoSharePointService` — linha 10378
Integração de comodato/SharePoint, indexação, cache, parsing de PDF e pesquisa por dados do comodato.
Métodos principais:
- `__init__`
- `_log`
- `ensure_cache_schema`
- `ensure_browser`
- `_show_login_instructions`
- `_refresh_requests_session_from_browser`
- `_load_index`
- `_save_index`
- `_normalize_sharepoint_url`
- `_is_same_domain`
- `_looks_like_folder_url`
- `_extract_links_from_current_page`
- `refresh_pdf_index`
- `_safe_filename_from_url`
- `_download_pdf`
- `_extract_text_from_pdf`
- `_clean_field`
- `parse_comodato_fields`
- `_hash_file`
- `upsert_cache_record`
- `_row_to_dict`
- `search_cache`
- `search_cache_like`
- `_terms_match_record`
- `search_remote`
- `search_local_then_remote`
- `close`

## Funções globais
- `configurar_playwright_browsers_portable` — linha 127
- `safe_extract_zip` — linha 415
- `normalize_enum_value` — linha 448
- `ensure_output_dir` — linha 2143
- `safe_text` — linha 2147
- `extract_all_dates_ddmmyyyy` — linha 2153
- `parse_date_ptbr` — linha 2157
- `extract_portal_warranty_service_info` — linha 2210
- `pick_best_end_date` — linha 2249
- `normalize_serial` — linha 2264
- `serial_is_reasonable` — linha 2270
- `now_stamp` — linha 2280
- `safe_filename_part` — linha 2284
- `_comodato_safe_get_service` — linha 10907
- `_patched_setup_database` — linha 10914
- `_patched_create_notebook` — linha 10923
- `_patched_setup_tabs` — linha 10931
- `_patched_app_init` — linha 10937
- `_patched_on_closing` — linha 10948
- `_patched_save_equipment` — linha 10957
- `_patched_create_backup` — linha 10983
- `_setup_comodato_fields` — linha 11056
- `_setup_comodato_tab` — linha 11084
- `_setup_comodato_search_tab` — linha 11098
- `_update_sharepoint_status_label` — linha 11138
- `_clear_comodato_display` — linha 11143
- `_display_comodato_data` — linha 11151
- `_show_item_not_found_message` — linha 11162
- `_ensure_sharepoint_login` — linha 11167
- `_populate_comodato_tree` — linha 11178
- `_search_comodato` — linha 11196
- `_on_comodato_tree_select` — linha 11231
