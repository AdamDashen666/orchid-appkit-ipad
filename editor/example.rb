require 'xcodeproj'
require 'fileutils'
root=File.expand_path('work/TrailStats')
FileUtils.mkdir_p(root)
FileUtils.cp_r('editor/Example/.',root)
Dir.chdir(root) do
  project=Xcodeproj::Project.new('TrailStats.xcodeproj')
  target=project.new_target(:command_line_tool, 'TrailStats', :osx, '14.0')
  support=project.main_group.new_group('Support','Support')
  target.add_file_references([project.main_group.new_file('main.swift'),support.new_file('Distance.swift')])
  project.main_group.new_file('Excluded.swift')
  target.frameworks_build_phase.files.to_a.each(&:remove_from_project)
  target.build_configurations.each do |cfg|
    cfg.build_settings['SWIFT_VERSION']='5.0'
    cfg.build_settings['PRODUCT_NAME']='TrailStats'
  end
  project.save
  scheme=Xcodeproj::XCScheme.new
  scheme.add_build_target(target)
  scheme.set_launch_target(target)
  scheme.save_as(project.path,'TrailStats',true)
end
