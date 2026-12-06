# korz-memmap - runs memmap.py after the final link, only when CONFIG_KORZ_MEMMAP=y.
if(CONFIG_KORZ_MEMMAP)
  # config: the copy in the user's config/ folder wins over the module's own defaults
  if(EXISTS ${ZMK_CONFIG}/memmap_config.h)
    set(_korz_memmap_cfg ${ZMK_CONFIG}/memmap_config.h)
  else()
    set(_korz_memmap_cfg ${CMAKE_CURRENT_LIST_DIR}/memmap_config.h)
  endif()

  if(DEFINED PYTHON_EXECUTABLE)
    set(_korz_memmap_py ${PYTHON_EXECUTABLE})
  elseif(DEFINED Python3_EXECUTABLE)
    set(_korz_memmap_py ${Python3_EXECUTABLE})
  else()
    set(_korz_memmap_py python3)
  endif()

  # Zephyr runs these after the final ELF is linked (the .map file exists by then).
  set_property(GLOBAL APPEND PROPERTY extra_post_build_commands
    COMMAND ${_korz_memmap_py} ${CMAKE_CURRENT_LIST_DIR}/memmap.py
            --dir ${PROJECT_BINARY_DIR}
            --config ${_korz_memmap_cfg}
    WORKING_DIRECTORY ${PROJECT_BINARY_DIR}
  )
endif()
